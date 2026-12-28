#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""市场数据看门狗：检查已提交快照的新鲜度，过期则补发触发对应工作流。

只读仓库内 data.json / scan_status.json / history_summary.json / history_status.json，
不请求 Steam；过期判断阈值与冷却时间由 watchdog.yml 的环境变量传入。
补发通过 GitHub REST API workflow_dispatch，使用 Actions 内置 GITHUB_TOKEN。
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BJ = timezone(timedelta(hours=8))

REPO = os.environ.get("REPO", "")
GH_TOKEN = os.environ.get("GH_TOKEN", "")

SCAN_STALE_MIN = int(os.environ.get("SCAN_STALE_MIN", "75"))
HIST_STALE_MIN = int(os.environ.get("HISTORY_STALE_MIN", "120"))
SCAN_COOLDOWN_MIN = int(os.environ.get("SCAN_COOLDOWN_MIN", "60"))
HIST_COOLDOWN_MIN = int(os.environ.get("HISTORY_COOLDOWN_MIN", "90"))

STATE_PATH = ROOT / "watchdog_state.json"
SCAN_WORKFLOW = ".github/workflows/scan.yml"
HISTORY_WORKFLOW = ".github/workflows/history.yml"


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def iso_age_min(value: str | None) -> float | None:
    if not value:
        return None
    try:
        t = datetime.fromisoformat(value)
        return (datetime.now(BJ) - t).total_seconds() / 60
    except Exception:
        return None


def ts_age_min(ts) -> float | None:
    if not ts:
        return None
    try:
        return (time.time() - int(ts)) / 60
    except (TypeError, ValueError):
        return None


def dispatch(workflow_file: str) -> int:
    url = f"https://api.github.com/repos/{REPO}/actions/workflows/{workflow_file}/dispatches"
    body = json.dumps({"ref": "main"}).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={
            "Authorization": f"Bearer {GH_TOKEN}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        print(f"[dispatch] {workflow_file} HTTP {e.code}: {e.read()[:200]!r}", flush=True)
        return e.code
    except Exception as e:  # noqa: BLE001 - 看门狗不能因网络抖动中断
        print(f"[dispatch] {workflow_file} 失败: {e}", flush=True)
        return 0


def main() -> int:
    state = load_json(STATE_PATH) or {}
    scan_age = hist_age = None
    scan_stale = hist_stale = False
    dispatched = False
    try:
        data = load_json(ROOT / "data.json")
        scan_status = load_json(ROOT / "scan_status.json")
        hist_summary = load_json(ROOT / "history_summary.json")
        hist_status = load_json(ROOT / "history_status.json")

        # 挂单新鲜度：优先 data.json 的时间戳，缺失/损坏时退回 scan_status.json。
        if data is None:
            scan_stale = True
            print("[scan] data.json 缺失或不可解析，按过期处理", flush=True)
        else:
            scan_age = ts_age_min(data.get("generated_ts"))
            if scan_age is None:
                scan_age = iso_age_min(data.get("generated_at"))
            if scan_age is None and scan_status:
                scan_age = iso_age_min(scan_status.get("generated_at") or scan_status.get("checked_at"))
            scan_stale = scan_age is None or scan_age > SCAN_STALE_MIN

        # 历史摘要新鲜度：优先 history_summary.json 的 generated_at，退回 history_status.json。
        if hist_summary is None:
            hist_stale = True
            print("[history] history_summary.json 缺失或不可解析，按过期处理", flush=True)
        else:
            hist_age = iso_age_min(hist_summary.get("generated_at"))
            if hist_age is None and hist_status:
                hist_age = iso_age_min(hist_status.get("fetched_at") or hist_status.get("checked_at"))
            hist_stale = hist_age is None or hist_age > HIST_STALE_MIN

        def fmt(age):
            return "未知" if age is None else f"{age:.0f} 分钟"

        print(f"[scan] 距今 {fmt(scan_age)}，阈值 {SCAN_STALE_MIN} 分钟，过期={scan_stale}", flush=True)
        print(f"[history] 距今 {fmt(hist_age)}，阈值 {HIST_STALE_MIN} 分钟，过期={hist_stale}", flush=True)
        print(f"[config] REPO={'已配置' if REPO else '缺失'}，GH_TOKEN={'已配置' if GH_TOKEN else '缺失'}", flush=True)

        now = time.time()

        last_scan = float(state.get("last_scan_dispatch", 0) or 0)
        if scan_stale and now - last_scan > SCAN_COOLDOWN_MIN * 60:
            if not REPO or not GH_TOKEN:
                print("[scan] 缺少 REPO/GH_TOKEN，无法补发", flush=True)
            else:
                code = dispatch(SCAN_WORKFLOW)
                if code in (201, 204):
                    state["last_scan_dispatch"] = int(now)
                    dispatched = True
                    print("[scan] 已补发触发 scan.yml", flush=True)
                else:
                    print(f"[scan] 补发未成功（HTTP {code}），本次不记录冷却", flush=True)
        elif scan_stale:
            print(f"[scan] 处于 {SCAN_COOLDOWN_MIN} 分钟冷却内，跳过补发", flush=True)

        last_hist = float(state.get("last_history_dispatch", 0) or 0)
        if hist_stale and now - last_hist > HIST_COOLDOWN_MIN * 60:
            if not REPO or not GH_TOKEN:
                print("[history] 缺少 REPO/GH_TOKEN，无法补发", flush=True)
            else:
                code = dispatch(HISTORY_WORKFLOW)
                if code in (201, 204):
                    state["last_history_dispatch"] = int(now)
                    dispatched = True
                    print("[history] 已补发触发 history.yml", flush=True)
                else:
                    print(f"[history] 补发未成功（HTTP {code}），本次不记录冷却", flush=True)
        elif hist_stale:
            print(f"[history] 处于 {HIST_COOLDOWN_MIN} 分钟冷却内，跳过补发", flush=True)
        return 0
    finally:
        # 无论上面是否抛异常，都落一份状态文件，保证提交步骤能拿到非空产物；
        # 字段缺失时写默认值，避免 JSON 解析回退成空 dict 丢掉上一次冷却记录。
        state["last_check_at"] = datetime.now(BJ).isoformat(timespec="seconds")
        state["last_scan_age_min"] = round(scan_age, 1) if scan_age is not None else None
        state["last_history_age_min"] = round(hist_age, 1) if hist_age is not None else None
        state["last_dispatch"] = bool(state.get("last_scan_dispatch") or state.get("last_history_dispatch"))
        try:
            STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:  # noqa: BLE001 - 状态写盘失败不能再抛，否则工作流直接红
            print(f"[watchdog] 状态写入失败: {e}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
