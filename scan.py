#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""凡修 Steam 市场自动扫描（GitHub Actions 用）

新版 Steam 社区市场使用 /market/actions?q=Search&qp=[...] 接口。
本脚本抓取 appid 3301840 当前所有在售物品的最低挂单，生成 data.json
与自包含的 index.html 行情页。

注意：未登录的 Steam 接口按美元（eCurrency=1）返回价格；脚本按固定汇率
USD_CNY_RATE 折算成人民币，用于横向比价。
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import random
import re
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
USD_CNY_RATE = float(os.environ.get("USD_CNY_RATE", "6.71"))
BJ = timezone(timedelta(hours=8))


class SteamError(Exception):
    pass


class SteamClient:
    def __init__(self, delay=(1.2, 2.0), retries=4, retry_base=15):
        self.delay = delay
        self.retries = max(0, int(retries))
        self.retry_base = max(1, int(retry_base))
        self._next_at = 0.0
        self.requests = 0

    def _wait(self, seconds):
        seconds = max(1, int(seconds))
        print(f"[退避] 等待 {seconds}s 后重试", flush=True)
        time.sleep(seconds)

    def get_json(self, url, timeout=30, retries=None):
        left = self.retries if retries is None else retries
        wait = self._next_at - time.time()
        if wait > 0:
            time.sleep(wait)
        self._next_at = time.time() + random.uniform(*self.delay)
        self.requests += 1
        req = urllib.request.Request(url, headers={
            "User-Agent": UA,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "x-valve-request-type": "queryAction",
            "Referer": f"{BASE}/market/search?appid={APPID}&l=schinese",
        })
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "replace")[:200]
            except Exception:
                pass
            # 429 是限流，503/502/504 是 Steam 网关抖动；都做指数退避。
            # 不写成递归，避免重试次数大时栈增长或参数意外丢失。
            if e.code == 429 and left > 0:
                try:
                    retry_after = int(str(e.headers.get("Retry-After", "")).strip())
                except Exception:
                    retry_after = 0
                wait_s = retry_after or (75 * (self.retries - left + 1))
                print(f"[限流] HTTP 429，剩余重试 {left} 次", flush=True)
                self._wait(wait_s)
                return self.get_json(url, timeout=timeout, retries=left - 1)
            if e.code in (500, 502, 503, 504) and left > 0:
                wait_s = self.retry_base * (2 ** (self.retries - left))
                print(f"[Steam 异常] HTTP {e.code}，剩余重试 {left} 次", flush=True)
                self._wait(wait_s)
                return self.get_json(url, timeout=timeout, retries=left - 1)
            raise SteamError(f"Steam 返回 HTTP {e.code} {body}".strip()) from e
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError,
                http.client.HTTPException, OSError) as e:
            if left > 0:
                wait_s = self.retry_base * (2 ** (self.retries - left))
                print(f"[网络异常] {type(e).__name__}: {e}，剩余重试 {left} 次", flush=True)
                self._wait(wait_s)
                return self.get_json(url, timeout=timeout, retries=left - 1)
            raise SteamError(f"连不上 Steam 社区：{e}") from e
        try:
            return json.loads(raw.decode("utf-8", "replace"))
        except ValueError as e:
            raise SteamError("Steam 返回的不是 JSON（可能被限流或接口改版）") from e


def parse_money(text):
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).strip().replace(",", "")
    m = re.search(r"\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None


def fetch_all_items(client, max_pages=30, page_size=100):
    items = {}
    start = 0
    total = None
    for page in range(max_pages):
        params = {
            "appid": APPID,
            "filters": {},
            "price": {"eCurrency": 1},
            "accessoryFilters": {},
            "start": start,
            "count": page_size,
            # 按物品名排序：名称唯一，分页不会因同价商品顺序漂移而漏项
            "sort": 1,
            "direction": 1,
        }
        qp = json.dumps([params], ensure_ascii=False, separators=(",", ":"))
        url = f"{BASE}/market/actions?" + urllib.parse.urlencode({"q": "Search", "qp": qp}) + "&l=schinese"
        resp = client.get_json(url)
        data = resp.get("data") if isinstance(resp, dict) else None
        if not isinstance(data, dict):
            raise SteamError("市场接口返回格式异常")
        if data.get("eResult") not in (None, 1):
            raise SteamError(f"市场接口 eResult={data.get('eResult')}")
        results = data.get("results") or []
        if total is None:
            total = int(data.get("total_count") or 0)
            print(f"[信息] Steam 报告共 {total} 件在售物品", flush=True)
        for r in results:
            desc = r.get("asset_description") or {}
            h = str(r.get("strHash") or desc.get("market_hash_name") or "").strip()
            usd = parse_money(r.get("strMinSellSubtotal"))
            if not h or usd is None or usd <= 0:
                continue
            prev = items.get(h)
            if prev is None or usd < prev["price_usd"]:
                items[h] = {
                    "hash_name": h,
                    "name": str(desc.get("name") or h).strip(),
                    "market_hash_name": str(desc.get("market_hash_name") or h).strip(),
                    "type": str(desc.get("type") or "").strip(),
                    "price_usd": usd,
                    "listings": int(r.get("cSellOrders") or 0),
                    "buy_order_count": int(r.get("cBuyOrders") or 0),
                    "e_currency": r.get("eCurrency"),
                }
        start += len(results)
        print(f"[扫描] 第 {page + 1} 页：累计 {len(items)} 件 / 总数 {total}", flush=True)
        if not results or (total and start >= total):
            break
        if len(results) < page_size:
            break
    if not items:
        raise SteamError("没有扫到任何挂单（可能 Steam 市场维护或被风控）")
    return list(items.values()), total or len(items)


def classify(name, typ=""):
    n = f"{name} {typ}"
    if "妖丹" in name:
        return "妖丹"
    if any(k in n for k in ("虚天灵晶", "虚天灵尘", "本源器髓", "洗灵石", "重塑珠")):
        return "本命法宝"
    if "功法" in n or typ in ("Gongfa Page",):
        return "功法"
    if any(k in n for k in ("箱", "符", "地图", "悟性", "时装", "包", "礼包", "资源包")):
        return "箱子/道具"
    if any(k in n for k in ("弓", "护甲", "头盔", "护腕", "护腰", "足履", "戒指",
                             "腰带", "宝珠", "项链", "信物", "傀儡", "法器")):
        return "装备"
    if any(k in n for k in ("至宝", "先天", "完美", "仙品", "极品", "上品", "中品", "下品", "凡品")):
        return "装备"
    return "其他"


def annotate(name, price_cents):
    """返回 (折算文案, 备注, 单点价格数值)。"""
    price = price_cents / 100.0
    if "锋魄妖丹" in name:
        if "高阶" in name:
            return f"¥{price / 5:.2f}/攻击点", "攻击 +5 / 占 5 丹元", round(price / 5, 4)
        return f"¥{price:.2f}/攻击点", "攻击 +1 / 占 1 丹元", round(price, 4)
    if "岩魄妖丹" in name:
        if "高阶" in name:
            return f"¥{price / 15:.2f}/防御点", "防御 +15 / 占 5 丹元", round(price / 15, 4)
        return f"¥{price / 3:.2f}/防御点", "防御 +3 / 占 1 丹元", round(price / 3, 4)
    if "血魄妖丹" in name:
        if "高阶" in name:
            return f"¥{price / 60:.3f}/生命点", "生命 +60 / 占 5 丹元", round(price / 60, 4)
        return f"¥{price / 12:.3f}/生命点", "生命 +12 / 占 1 丹元", round(price / 12, 4)
    notes = {
        "虚天灵晶": "本命法宝升级材料",
        "本源器髓": "本命法宝升级材料",
        "虚天灵尘": "本命法宝升级材料",
        "洗灵石": "洗练一个法宝被动槽",
        "重塑珠": "重选本命法宝器型",
    }
    for k, v in notes.items():
        if k in name:
            return "—", v, None
    if "至宝" in name:
        return "—", "至宝品质", None
    return "—", "", None


def build_rows(raw_items, rate):
    rows = []
    for it in raw_items:
        name = it["name"]
        cat = classify(name, it.get("type", ""))
        price_cents = int(round(it["price_usd"] * rate * 100))
        unit, note, unit_num = annotate(name, price_cents)
        h = it["hash_name"]
        rows.append({
            "name": name,
            "hash_name": h,
            "market_hash_name": it.get("market_hash_name", h),
            "type": it.get("type", ""),
            "category": cat,
            "price": round(price_cents / 100.0, 2),
            "price_cents": price_cents,
            "price_usd": round(it["price_usd"], 2),
            "listings": it["listings"],
            "buy_order_count": int(it.get("buy_order_count") or 0),
            "unit": unit,
            "unit_num": unit_num,
            "note": note,
            "url": "https://steamcommunity.com/market/listings/3301840/" + urllib.parse.quote(h, safe=""),
        })
    rows.sort(key=lambda r: (r["price"], -r["listings"], r["name"]))
    return rows


def render_html(template, data):
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return template.replace("__MARKET_DATA_JSON__", payload)


def atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def load_history_summary(path=None):
    """读取 history.py 生成的历史成交摘要；不存在时返回空字典，不影响挂单扫描。"""
    p = Path(path) if path else HERE / "history_summary.json"
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def attach_history(rows, summary):
    """把 7/14 日成交量加权均价合并进行情行，页面和 CSV 共用。"""
    hist_items = (summary or {}).get("items") or {}
    attached = 0
    for row in rows:
        hs = hist_items.get(row.get("hash_name"))
        if not isinstance(hs, dict):
            continue
        compact = {}
        price_keys = ("d3", "d7", "m7", "d14", "m14", "d30", "m30", "lo30", "hi30", "last")
        for src in price_keys:
            val = hs.get(src)
            if val is not None:
                compact[src] = round(float(val), 3)
        for src in ("v3", "v7", "s7", "v14", "s14", "v30", "s30", "lts"):
            val = hs.get(src)
            if val is not None:
                compact[src] = int(val)
        series = hs.get("series30")
        if isinstance(series, list) and series:
            compact["series30"] = [[int(p[0]), round(float(p[1]), 3)] for p in series if isinstance(p, list) and len(p) >= 2]
        if hs.get("fetched_at"):
            compact["fetched_at"] = str(hs["fetched_at"])
        if compact:
            row["hist"] = compact
            attached += 1
    return attached


def write_status(path, ok, **extra):
    status = {
        "ok": bool(ok),
        "checked_at": datetime.now(BJ).isoformat(timespec="seconds"),
    }
    status.update(extra)
    try:
        atomic_write(path, json.dumps(status, ensure_ascii=False, indent=1))
    except Exception as e:
        print(f"[警告] 状态文件写入失败：{e}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "data.json"))
    ap.add_argument("--html", default=str(HERE / "index.html"))
    ap.add_argument("--template", default=str(HERE / "template.html"))
    ap.add_argument("--status", default=str(HERE / "scan_status.json"))
    ap.add_argument("--rate", type=float, default=USD_CNY_RATE)
    ap.add_argument("--retries", type=int, default=int(os.environ.get("STEAM_RETRIES", "4")))
    ap.add_argument("--retry-base", type=int, default=int(os.environ.get("STEAM_RETRY_BASE", "15")))
    ap.add_argument("--history-summary", default=str(HERE / "history_summary.json"))
    ap.add_argument("--html-only", action="store_true",
                    help="不请求 Steam，读取现有 data.json 并按当前模板/历史摘要重新渲染 index.html（离线重建用）")
    args = ap.parse_args()

    out_path = Path(args.out)
    if args.html_only:
        # 离线重建：不访问 Steam；沿用现有挂单快照，只把最新历史摘要并入并重渲染页面。
        data = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {"items": []}
        rows = [r for r in (data.get("items") or []) if isinstance(r, dict) and (r.get("price") or 0) > 0]
        history_summary = load_history_summary(args.history_summary)
        attach_history(rows, history_summary)
        data["items"] = rows
        data["history_generated_at"] = history_summary.get("generated_at", data.get("history_generated_at", ""))
        atomic_write(out_path, json.dumps(data, ensure_ascii=False, indent=1))
        template_path = Path(args.template)
        if template_path.exists():
            html_text = render_html(template_path.read_text(encoding="utf-8"), data)
            atomic_write(args.html, html_text)
        print(f"[离线重建] 共 {len(rows)} 件，已重渲染 {args.html}", flush=True)
        return 0

    t0 = time.time()
    client = SteamClient(retries=args.retries, retry_base=args.retry_base)
    raw_items, total = fetch_all_items(client)
    rows = build_rows(raw_items, args.rate)
    history_summary = load_history_summary(args.history_summary)
    hist_count = attach_history(rows, history_summary)
    generated_at = datetime.now(BJ).isoformat(timespec="seconds")
    data = {
        "generated_at": generated_at,
        "generated_ts": int(time.time()),
        "scan_seconds": round(time.time() - t0, 1),
        "requests": client.requests,
        "appid": APPID,
        "currency": "CNY",
        "usd_cny_rate": args.rate,
        "price_note": "Steam 未登录接口以美元计价，按固定汇率折算人民币",
        "total": total,
        "scanned": len(rows),
        "history_generated_at": history_summary.get("generated_at", ""),
        "history_note": "历史成交为成交量加权均价；窗口以历史刷新时间为终点，没有近期成交的条目不显示折价",
        "history_covered": hist_count,
        "items": rows,
    }
    # 先完成全部抓取和渲染，再原子替换；抓取失败时不会留下半截或空的数据。
    atomic_write(out_path, json.dumps(data, ensure_ascii=False, indent=1))

    template_path = Path(args.template)
    if template_path.exists():
        html_text = render_html(template_path.read_text(encoding="utf-8"), data)
        atomic_write(args.html, html_text)
    write_status(args.status, True, generated_at=generated_at, total=total,
                 scanned=len(rows), scan_seconds=data["scan_seconds"])

    cats = {}
    for r in rows:
        cats[r["category"]] = cats.get(r["category"], 0) + 1
    print(f"[完成] 共 {len(rows)} 件，用时 {data['scan_seconds']}s，{generated_at}", flush=True)
    print("[分类] " + " / ".join(f"{k} {v}" for k, v in sorted(cats.items(), key=lambda kv: -kv[1])), flush=True)
    for r in rows:
        if any(k in r["name"] for k in ("锋魄妖丹", "血魄妖丹", "岩魄妖丹", "虚天灵晶")):
            print(f"  {r['name']}  ¥{r['price']:.2f} (${r['price_usd']:.2f})  x{r['listings']}  {r['unit']}  {r['note']}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SteamError as e:
        print(f"[失败] {e}", file=sys.stderr)
        status_path = HERE / "scan_status.json"
        for i, arg in enumerate(sys.argv):
            if arg == "--status" and i + 1 < len(sys.argv):
                status_path = Path(sys.argv[i + 1])
        write_status(status_path, False, error=str(e),
                     note="本次未覆盖 data.json / index.html，继续保留上一次成功快照")
        sys.exit(1)
