#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""凡修 Steam 市场自动扫描（GitHub Actions 用）

抓取 Steam 社区市场 appid 3301840 当前所有在售物品的最低挂单，
生成 data.json 与自包含的 index.html 行情页。
"""
from __future__ import annotations

import argparse
import http.cookiejar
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
CURRENCY = 23  # CNY
COUNTRY = "CN"
BJ = timezone(timedelta(hours=8))


class SteamError(Exception):
    pass


class SteamClient:
    def __init__(self, delay=(2.0, 2.8)):
        self.delay = delay
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )
        self._next_at = 0.0
        self.requests = 0

    def get_json(self, url, timeout=30, retries=3):
        wait = self._next_at - time.time()
        if wait > 0:
            time.sleep(wait)
        self._next_at = time.time() + random.uniform(*self.delay)
        self.requests += 1
        req = urllib.request.Request(url, headers={
            "User-Agent": UA,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": BASE + "/market/",
        })
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            if e.code == 429 and retries > 0:
                wait_s = 60
                print(f"[限流] HTTP 429，等待 {wait_s}s 后重试（剩 {retries} 次）", flush=True)
                time.sleep(wait_s)
                return self.get_json(url, timeout=timeout, retries=retries - 1)
            if e.code >= 500 and retries > 0:
                wait_s = 10
                print(f"[Steam 异常] HTTP {e.code}，等待 {wait_s}s 后重试", flush=True)
                time.sleep(wait_s)
                return self.get_json(url, timeout=timeout, retries=retries - 1)
            raise SteamError(f"Steam 返回 HTTP {e.code}") from e
        except (urllib.error.URLError, socket.timeout, TimeoutError) as e:
            if retries > 0:
                wait_s = 8
                print(f"[网络异常] {e}，等待 {wait_s}s 后重试", flush=True)
                time.sleep(wait_s)
                return self.get_json(url, timeout=timeout, retries=retries - 1)
            raise SteamError(f"连不上 Steam 社区：{e}") from e
        try:
            return json.loads(raw.decode("utf-8", "replace"))
        except ValueError as e:
            raise SteamError("Steam 返回的不是 JSON（可能被限流或接口改版）") from e


def parse_int(text):
    if text is None:
        return 0
    if isinstance(text, (int, float)):
        return int(text)
    m = re.search(r"\d[\d,]*", str(text))
    return int(m.group(0).replace(",", "")) if m else 0


def fetch_all_items(client, max_pages=60):
    items = {}
    start = 0
    total = None
    for page in range(max_pages):
        q = urllib.parse.urlencode({
            "query": "",
            "start": start,
            "count": 100,
            "search_descriptions": 0,
            "sort_column": "price",
            "sort_dir": "asc",
            "appid": APPID,
            "norender": 1,
            "currency": CURRENCY,
            "country": COUNTRY,
            "l": "schinese",
        })
        data = client.get_json(f"{BASE}/market/search/render/?{q}")
        if not isinstance(data, dict):
            raise SteamError("市场搜索返回格式异常")
        if data.get("success") is False:
            raise SteamError("市场搜索返回 success=false（可能被限流）")
        results = data.get("results") or []
        if total is None:
            total = parse_int(data.get("total_count"))
            print(f"[信息] Steam 报告共 {total} 件在售物品", flush=True)
        for r in results:
            h = str(r.get("hash_name") or "").strip()
            sp = r.get("sell_price")
            if not h or sp is None:
                continue
            name = str(r.get("name") or h).strip()
            desc = r.get("asset_description") or {}
            typ = str(desc.get("type") or r.get("type") or "").strip()
            price_cents = int(sp)
            prev = items.get(h)
            if prev is None or price_cents < prev["price_cents"]:
                items[h] = {
                    "hash_name": h,
                    "name": name,
                    "type": typ,
                    "price_cents": price_cents,
                    "listings": parse_int(r.get("sell_listings")),
                }
        start += len(results)
        print(f"[扫描] 第 {page + 1} 页：累计 {len(items)} 件 / 总数 {total}", flush=True)
        if not results or (total and start >= total):
            break
        if len(results) < 100:
            break
    if not items:
        raise SteamError("没有扫到任何挂单（可能 Steam 市场维护或被风控）")
    return list(items.values()), total or len(items)


def classify(name, typ=""):
    n = f"{name} {typ}"
    if "妖丹" in n or typ in ("Pill", "丹药"):
        return "妖丹"
    if any(k in n for k in ("虚天灵晶", "虚天灵尘", "本源器髓", "洗灵石", "重塑珠")):
        return "本命法宝"
    if "功法" in n or "功法页" in n or typ == "Gongfa Page":
        return "功法"
    if any(k in n for k in ("箱", "符", "地图", "悟性", "时装", "包", "礼包")):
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


def build_rows(raw_items):
    rows = []
    for it in raw_items:
        name = it["name"]
        cat = classify(name, it.get("type", ""))
        unit, note, unit_num = annotate(name, it["price_cents"])
        h = it["hash_name"]
        rows.append({
            "name": name,
            "hash_name": h,
            "type": it.get("type", ""),
            "category": cat,
            "price": round(it["price_cents"] / 100.0, 2),
            "price_cents": it["price_cents"],
            "listings": it["listings"],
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "data.json"))
    ap.add_argument("--html", default=str(HERE / "index.html"))
    ap.add_argument("--template", default=str(HERE / "template.html"))
    args = ap.parse_args()

    t0 = time.time()
    client = SteamClient()
    raw_items, total = fetch_all_items(client)
    rows = build_rows(raw_items)
    generated_at = datetime.now(BJ).isoformat(timespec="seconds")
    data = {
        "generated_at": generated_at,
        "generated_ts": int(time.time()),
        "scan_seconds": round(time.time() - t0, 1),
        "requests": client.requests,
        "appid": APPID,
        "currency": "CNY",
        "total": total,
        "scanned": len(rows),
        "items": rows,
    }
    out_path = Path(args.out)
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    template_path = Path(args.template)
    if template_path.exists():
        html_text = render_html(template_path.read_text(encoding="utf-8"), data)
        Path(args.html).write_text(html_text, encoding="utf-8")

    cats = {}
    for r in rows:
        cats[r["category"]] = cats.get(r["category"], 0) + 1
    print(f"[完成] 共 {len(rows)} 件，用时 {data['scan_seconds']}s，{generated_at}", flush=True)
    print("[分类] " + " / ".join(f"{k} {v}" for k, v in sorted(cats.items(), key=lambda kv: -kv[1])), flush=True)
    for r in rows:
        if any(k in r["name"] for k in ("锋魄妖丹", "虚天灵晶")):
            print(f"  {r['name']}  ¥{r['price']:.2f}  x{r['listings']}  {r['unit']}  {r['note']}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SteamError as e:
        print(f"[失败] {e}", file=sys.stderr)
        sys.exit(1)