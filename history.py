#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""增量刷新 Steam 市场历史成交，并生成 7/14/30 日成交量加权摘要。

Steam 的 /market/pricehistory/ 老接口已对脚本返回 400；当前可用的是
/market/actions?q=QueryPriceHistory&qp=[appid,hash_name]，需要带
x-valve-request-type: queryAction。此前 GitHub Actions 已验证该线路可用。

只刷新：功法全部书页 + 本命法宝 + 妖丹 + 既有历史缓存条目。
箱子/道具不主动请求，避免每天几百次无用抓取；旧缓存仍会保留并纳入摘要。
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import random
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = os.environ.get("STEAM_COMMUNITY_BASE", "https://steamcommunity.com").rstrip("/")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
APPID = 3301840
BJ = timezone(timedelta(hours=8))
TARGET_CATS = {"功法", "本命法宝", "妖丹"}
# 主号当前在练/计划练的功法与被动关键词；历史刷新优先覆盖这些条目。
PRIORITY_KEYWORDS = ("会心", "凝神", "长春", "寒锋", "破妄", "焚金", "沸海", "赤傀", "归元", "护体")
DAY = 86400


class HistoryError(Exception):
    pass


def now_bj() -> str:
    return datetime.now(BJ).isoformat(timespec="seconds")


def atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def request_json(url: str, timeout: int = 35) -> dict:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": f"{BASE}/market/?l=schinese",
        "x-valve-request-type": "queryAction",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    body = json.loads(raw.decode("utf-8", "replace"))
    if not isinstance(body, dict):
        raise HistoryError("返回不是 JSON 对象")
    return body


def fetch_history(hash_name: str, retries: int = 5, base_sleep: int = 5, timeout: int = 35) -> list:
    qp = json.dumps([APPID, hash_name], ensure_ascii=False, separators=(",", ":"))
    url = f"{BASE}/market/actions?" + urllib.parse.urlencode({
        "q": "QueryPriceHistory", "qp": qp, "l": "schinese",
    })
    last = ""
    for attempt in range(retries + 1):
        try:
            body = request_json(url, timeout=timeout)
            data = body.get("data") if isinstance(body, dict) else None
            prices = (data or {}).get("prices") if isinstance(data, dict) else None
            if prices is None:
                # 空价格不是错误：很多低层书页近期没有成交。
                if isinstance(data, dict):
                    return []
                raise HistoryError(f"返回缺少 data.prices：{str(body)[:120]}")
            out = []
            for row in prices:
                if not isinstance(row, dict):
                    continue
                try:
                    ts = int(row.get("time") or 0)
                    usd = float(row.get("price_median") or 0)
                    purchases = int(row.get("purchases") or 0)
                except (TypeError, ValueError):
                    continue
                if ts > 0 and usd > 0:
                    out.append([ts, round(usd, 6), purchases])
            out.sort(key=lambda x: x[0])
            return out
        except urllib.error.HTTPError as e:
            retry_after = 0
            try:
                retry_after = int(str(e.headers.get("Retry-After", "")).strip())
            except Exception:
                pass
            last = f"HTTP {e.code}"
            if e.code == 429 and attempt < retries:
                wait = retry_after or max(30, base_sleep * (attempt + 1) * 4)
                print(f"[限流] {hash_name}: 429，等待 {wait}s 后重试（{attempt + 1}/{retries}）", flush=True)
                time.sleep(wait)
                continue
            if e.code in (500, 502, 503, 504) and attempt < retries:
                wait = base_sleep * (2 ** attempt)
                print(f"[异常] {hash_name}: {last}，等待 {wait}s 后重试", flush=True)
                time.sleep(wait)
                continue
            raise HistoryError(f"HTTP {e.code}") from e
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError,
                http.client.HTTPException, OSError, ValueError, HistoryError) as e:
            last = f"{type(e).__name__}: {e}"
            if attempt < retries:
                wait = base_sleep * (2 ** attempt)
                print(f"[网络异常] {hash_name}: {last}，等待 {wait}s 后重试", flush=True)
                time.sleep(wait)
                continue
            raise HistoryError(last) from e
    raise HistoryError(last or "未知错误")


def merge_legacy(unified: dict) -> dict:
    """把旧的 history_select/passive 合并进统一缓存；统一缓存优先。"""
    items = unified.setdefault("items", {})
    for name in ("history_select.json", "history_passive.json"):
        legacy = load_json(HERE / name, {})
        if isinstance(legacy, dict):
            for key, row in (legacy.get("items") or {}).items():
                if key not in items and isinstance(row, dict) and row.get("prices"):
                    items[key] = row
    return unified


def summarize(unified: dict, rate: float, data: dict) -> dict:
    """按成交量加权计算 3/7/14/30 日均价、加权中位价与成交天数。

    稳健价用「成交量加权中位数」：单笔异常高价/低价不会像均价那样被放大；
    同时保留加权均价和最近成交，前端只在 14 日成交>=5 笔且 7 日>=2 个成交日时标折价。
    """
    ref_ts = int(datetime.now(BJ).timestamp())
    rows = {}
    items = unified.get("items") or {}
    by_hash = {x.get("hash_name"): x for x in data.get("items", []) if isinstance(x, dict)}
    for h, item in items.items():
        if not isinstance(item, dict):
            continue
        prices = []
        for p in item.get("prices") or []:
            try:
                ts, usd, purchases = int(p[0]), float(p[1]), int(p[2])
            except (TypeError, ValueError, IndexError):
                continue
            if ts > 0 and usd > 0:
                prices.append((ts, usd, max(0, purchases)))
        if not prices:
            continue
        prices.sort()

        def window(days):
            cut = ref_ts - days * DAY
            chosen = [(ts, usd, purchases) for ts, usd, purchases in prices if ts >= cut and purchases > 0]
            if not chosen:
                return None, 0, None, 0
            volume = sum(p for _, _, p in chosen)
            avg_usd = sum(usd * p for _, usd, p in chosen) / volume
            ordered = sorted(chosen, key=lambda x: x[1])
            half = volume / 2.0
            acc = 0
            median_usd = ordered[-1][1]
            for _, usd, p in ordered:
                acc += p
                if acc >= half:
                    median_usd = usd
                    break
            sale_days = len({ts // DAY for ts, _, _ in chosen})
            return round(avg_usd * rate, 4), volume, round(median_usd * rate, 4), sale_days

        avg3, vol3, med3, days3 = window(3)
        avg7, vol7, med7, days7 = window(7)
        avg14, vol14, med14, days14 = window(14)
        avg30, vol30, med30, days30 = window(30)

        # 近 30 日按成交日聚合的成交量加权均价序列（人民币），供页面画迷你折线与分位；
        # 只保留有成交的日子，最多 30 个点。序列为空时页面不展示对应信号。
        cut30 = ref_ts - 30 * DAY
        chosen30 = [(ts, usd, p) for ts, usd, p in prices if ts >= cut30 and p > 0]
        by_day = {}
        for ts, usd, purchases in chosen30:
            bucket = by_day.setdefault(ts // DAY, [0.0, 0])
            bucket[0] += usd * purchases
            bucket[1] += purchases
        series30 = [[day, round(wv / vol * rate, 4)] for day, (wv, vol) in sorted(by_day.items()) if vol > 0]
        series30 = series30[-30:]
        # lo30/hi30 与页面 seriesMin/seriesMax 同一口径：近 30 日成交日加权均价的最低/最高，
        # 不再取逐笔成交价极值（单笔异常低价会把低点压得过低，与「新低」标签自相矛盾）。
        lo30 = round(min(u for _, u in series30), 4) if series30 else None
        hi30 = round(max(u for _, u in series30), 4) if series30 else None

        last_ts, last_usd, _ = prices[-1]
        cur = by_hash.get(h)
        rows[h] = {
            "n": (cur or {}).get("name") or item.get("name") or h,
            "d3": avg3, "v3": vol3, "m3": med3,
            "d7": avg7, "v7": vol7, "m7": med7, "s7": days7,
            "d14": avg14, "v14": vol14, "m14": med14, "s14": days14,
            "d30": avg30, "v30": vol30, "m30": med30, "s30": days30,
            "series30": series30,
            "lo30": lo30, "hi30": hi30,
            "last": round(last_usd * rate, 4),
            "lts": last_ts,
            "days": len({ts // DAY for ts, _, _ in prices}),
            "fetched_at": item.get("fetched_at") or "",
        }
    return {
        "generated_at": now_bj(),
        "rate": rate,
        "window_note": "窗口以生成时间为终点；d=成交量加权均价，m=成交量加权中位价，s=有成交天数；v=成交量（笔数）；series30=近30日成交日加权均价序列，lo30/hi30=30日成交日加权均价最低/最高（与页面 seriesMin/seriesMax 同口径）",
        "items": rows,
    }

def build_status(ok: bool, total: int = 0, updated: int = 0, failed: list | None = None, elapsed: float = 0, note: str = "") -> dict:
    return {
        "ok": bool(ok),
        "checked_at": now_bj(),
        "fetched_at": now_bj(),
        "total": total,
        "updated": updated,
        "failed": len(failed or []),
        "failed_sample": (failed or [])[:10],
        "elapsed_seconds": round(elapsed, 1),
        "note": note,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(HERE / "data.json"))
    ap.add_argument("--history", default=str(HERE / "history_data.json"))
    ap.add_argument("--summary", default=str(HERE / "history_summary.json"))
    ap.add_argument("--status", default=str(HERE / "history_status.json"))
    ap.add_argument("--rate", type=float, default=float(os.environ.get("USD_CNY_RATE", "6.71")))
    ap.add_argument("--delay", type=float, default=1.25)
    ap.add_argument("--retries", type=int, default=5)
    ap.add_argument("--offset", type=int, default=0, help="跳过前 N 个（用于分批刷新）")
    ap.add_argument("--limit", type=int, default=0, help="只刷新前 N 个，调试用")
    ap.add_argument("--only", default="", help="只匹配名称或 hash_name 的子串，调试用")
    ap.add_argument("--summarize-only", action="store_true")
    ap.add_argument("--min-age-hours", type=float, default=0, help="距上次刷新不足该小时的条目跳过")
    ap.add_argument("--priority", action="store_true", help="只刷新主号重点功法/被动")
    ap.add_argument("--exclude-priority", action="store_true", help="跳过主号重点功法/被动，用于轮换其他条目")
    ap.add_argument("--stale-first", action="store_true", help="按历史上次刷新时间从旧到新排序，优先刷新最旧的")
    ap.add_argument("--dry-run", action="store_true", help="只打印待刷新列表，不请求 Steam")
    args = ap.parse_args()

    t0 = time.time()
    data = load_json(Path(args.data), {})
    if not data.get("items"):
        print("[失败] data.json 不存在或没有 items", file=sys.stderr)
        return 1
    unified_path = Path(args.history)
    unified = load_json(unified_path, {"items": {}})
    if not isinstance(unified, dict):
        unified = {"items": {}}
    unified = merge_legacy(unified)
    # 兼容很老的格式：顶层直接是 hash -> {prices:...}
    if "items" not in unified:
        unified = {"items": unified}

    all_items = data.get("items") or []
    by_hash = {x.get("hash_name"): x for x in all_items}
    universe = []
    seen = set()
    for x in all_items:
        if x.get("category") in TARGET_CATS and x.get("hash_name") and x["hash_name"] not in seen:
            universe.append(x["hash_name"]); seen.add(x["hash_name"])
    if args.only:
        needle = args.only.lower()
        universe = [h for h in universe if needle in h.lower() or needle in str((by_hash.get(h) or {}).get("name", "")).lower()]

    def is_priority(h: str) -> bool:
        it = by_hash.get(h) or {}
        text = (str(it.get("name", "")) + " " + h).lower()
        return any(k.lower() in text for k in PRIORITY_KEYWORDS)

    if args.priority:
        universe = [h for h in universe if is_priority(h)]
    elif args.exclude_priority:
        universe = [h for h in universe if not is_priority(h)]

    # 按 hash_name 稳定排序，保证分时批次不会因行情页按价格排序而变化。
    universe.sort(key=lambda x: x.lower())
    if args.stale_first:
        hist_items = unified.get("items") or {}

        def fetched_ts(h: str) -> float:
            row = hist_items.get(h) or {}
            try:
                return float(row.get("fetched_at_ts") or 0)
            except (TypeError, ValueError):
                return 0.0

        universe.sort(key=lambda h: (fetched_ts(h), h.lower()))
    if args.offset > 0:
        universe = universe[args.offset:]
    if args.limit:
        universe = universe[:args.limit]
    if args.dry_run:
        print("[dry-run] 将刷新", len(universe), "项：")
        for h in universe:
            print(" -", (by_hash.get(h) or {}).get("name") or h)
        return 0

    updated = 0
    failed = []
    if not args.summarize_only:
        # 每个条目记住本次刷新时间，支持跳过太新的条目。
        last_attempt_path = HERE / ".history_attempts.json"
        attempts = load_json(last_attempt_path, {})
        eligible = []
        now_ts = time.time()
        for h in universe:
            try:
                last = float(attempts.get(h, 0))
            except (TypeError, ValueError):
                last = 0
            if args.min_age_hours > 0 and now_ts - last < args.min_age_hours * 3600:
                continue
            eligible.append(h)
        print(f"[历史] 待刷新 {len(eligible)} / {len(universe)} 项（目标含功法/本命法宝/妖丹/旧缓存）", flush=True)
        for idx, h in enumerate(eligible, 1):
            it = by_hash.get(h) or {}
            name = it.get("name") or (unified.get("items", {}).get(h) or {}).get("name") or h
            try:
                prices = fetch_history(h, retries=args.retries)
                old = (unified.get("items") or {}).get(h) or {}
                if prices:
                    # 只保留最近 180 天的点，避免长期无限膨胀；旧接口通常只给约90天。
                    cutoff = int(time.time()) - 180 * DAY
                    prices = [p for p in prices if p[0] >= cutoff]
                    unified.setdefault("items", {})[h] = {
                        "name": it.get("name") or old.get("name") or name,
                        "current_usd": it.get("price_usd", old.get("current_usd")),
                        "prices": prices,
                        "fetched_at": now_bj(),
                        "fetched_at_ts": int(time.time()),
                    }
                    updated += 1
                elif old:
                    # 没成交：保留旧数据，不把旧记录误清空。
                    pass
                attempts[h] = time.time()
                print(f"[{idx}/{len(eligible)}] {name}: {len(prices)} 个成交日", flush=True)
            except Exception as e:
                failed.append({"name": name, "hash": h, "error": str(e)[:160]})
                print(f"[{idx}/{len(eligible)}] 失败 {name}: {e}", flush=True)
            if args.delay > 0 and idx < len(eligible):
                time.sleep(args.delay + random.uniform(0, args.delay * 0.3))
        atomic_write(last_attempt_path, json.dumps(attempts, ensure_ascii=False, indent=0))
        unified["fetched_at"] = now_bj()
        unified["rate"] = args.rate
        unified["target_categories"] = sorted(TARGET_CATS)
        if updated or failed:
            atomic_write(unified_path, json.dumps(unified, ensure_ascii=False, separators=(",", ":")))

    summary = summarize(unified, args.rate, data)
    atomic_write(Path(args.summary), json.dumps(summary, ensure_ascii=False, separators=(",", ":")))
    status = build_status(
        ok=(not failed), total=len(universe), updated=updated, failed=failed, elapsed=time.time() - t0,
        note=("摘要已重建" if args.summarize_only else "仅刷新目标分类；失败条目保留旧缓存"),
    )
    atomic_write(Path(args.status), json.dumps(status, ensure_ascii=False, indent=1))
    print(f"[完成] 更新 {updated} 项，失败 {len(failed)} 项，摘要 {len(summary['items'])} 项，用时 {status['elapsed_seconds']}s", flush=True)
    return 0 if (not failed or updated) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("[中断]", file=sys.stderr)
        sys.exit(130)
