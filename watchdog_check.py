#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""市场数据看门狗：检查已提交快照的新鲜度，过期时直接在本工作流内执行 scan.py / history.py。

为什么不再用 workflow_dispatch：
  GitHub 默认不允许 Actions 内置 GITHUB_TOKEN 创建新的 workflow run（旧方案在真实仓库里
  last_dispatch 一直为 false），而免费仓库的 schedule 经常漏班/延迟。改为直接执行后，
  只依赖本工作流已有的 contents: write 权限即可把最新数据提交回 main。

判定：
  - 挂单：data.json 的 generated_ts（缺省退回 scan_status.generated_at）距今 > SCAN_STALE_MIN 分钟；
  - 历史：history_summary.json 的 generated_at 距今 > HISTORY_STALE_MIN 分钟；
  - 冷却：成功后记 last_scan_refresh_ts / last_history_refresh_ts，冷却期内不重复执行。
用法：
  python3 watchdog_check.py            # 正常执行
  python3 watchdog_check.py --dry-run  # 只打印判断与计划
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BJ = timezone(timedelta(hours=8))

SCAN_STALE_MIN = int(os.environ.get("SCAN_STALE_MIN", "75"))
HIST_STALE_MIN = int(os.environ.get("HISTORY_STALE_MIN", "120"))
SCAN_COOLDOWN_MIN = int(os.environ.get("SCAN_COOLDOWN_MIN", "60"))
HIST_COOLDOWN_MIN = int(os.environ.get("HIST_COOLDOWN_MIN", "90"))
HIST_MODE = os.environ.get("WATCHDOG_HIST_MODE", "auto")
SCAN_TIMEOUT = int(os.environ.get("WATCHDOG_SCAN_TIMEOUT", "1500"))
HIST_TIMEOUT = int(os.environ.get("WATCHDOG_HIST_TIMEOUT", "1200"))
REBUILD_TIMEOUT = int(os.environ.get("WATCHDOG_REBUILD_TIMEOUT", "300"))

STATE_PATH = ROOT / "watchdog_state.json"


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def iso_age_min(value) -> float | None:
    if not value or not isinstance(value, str):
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


def hist_args() -> list:
    """优先批次与轮换批次沿用 history.yml 的调度规则（北京时间 03/05 点优先主号功法）。"""
    hour = datetime.now(BJ).hour
    if HIST_MODE == "priority" or (HIST_MODE == "auto" and hour in (3, 5)):
        return ["--priority", "--stale-first", "--limit", "16", "--delay", "4.5", "--retries", "1"]
    return ["--exclude-priority", "--stale-first", "--limit", "10", "--delay", "4.5", "--retries", "1"]


def run(cmd: list, timeout: int) -> int:
    print("[run] " + " ".join(cmd), flush=True)
    try:
        return subprocess.run(cmd, cwd=str(ROOT), timeout=timeout).returncode
    except subprocess.TimeoutExpired:
        print(f"[timeout] {' '.join(cmd)} 超过 {timeout}s", flush=True)
        return 124
    except Exception as e:  # noqa: BLE001 - 看门狗不能因单个命令异常中断落盘
        print(f"[run] 启动失败: {e}", flush=True)
        return 127


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只判断并打印计划，不执行子进程、不写状态")
    ap.add_argument("--force-scan", action="store_true")
    ap.add_argument("--force-history", action="store_true")
    args = ap.parse_args(argv)

    state = load_json(STATE_PATH) or {}
    scan_age = hist_age = None
    scan_stale = hist_stale = False
    try:
        data = load_json(ROOT / "data.json")
        scan_status = load_json(ROOT / "scan_status.json")
        hist_summary = load_json(ROOT / "history_summary.json")
        hist_status = load_json(ROOT / "history_status.json")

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

        now = time.time()
        plan = []
        last_scan = float(state.get("last_scan_refresh_ts", 0) or 0)
        last_hist = float(state.get("last_history_refresh_ts", 0) or 0)
        scan_cool = (now - last_scan) <= SCAN_COOLDOWN_MIN * 60
        hist_cool = (now - last_hist) <= HIST_COOLDOWN_MIN * 60

        if args.force_history or (hist_stale and not hist_cool):
            plan.append("history")
        elif hist_stale:
            print(f"[history] 处于 {HIST_COOLDOWN_MIN} 分钟冷却内，跳过", flush=True)
        if args.force_scan or (scan_stale and not scan_cool):
            plan.append("scan")
        elif scan_stale:
            print(f"[scan] 处于 {SCAN_COOLDOWN_MIN} 分钟冷却内，跳过", flush=True)

        print(f"[plan] {' -> '.join(plan) if plan else '无需刷新（数据新鲜）'}", flush=True)
        if args.dry_run:
            return 0

        hist_ok = scan_ok = None
        # 先补历史再扫挂单：scan.py 会并入最新 history_summary 并重建 index.html。
        if "history" in plan:
            code = run([sys.executable, "history.py"] + hist_args(), HIST_TIMEOUT)
            if code == 0:
                rc2 = run([sys.executable, "scan.py", "--html-only"], REBUILD_TIMEOUT)
                hist_ok = rc2 == 0
                if hist_ok:
                    state["last_history_refresh_ts"] = int(now)
                print(f"[history] 直接刷新成功（离线重建 rc={rc2}）", flush=True)
            else:
                hist_ok = False
                print(f"[history] 直接刷新失败 rc={code}", flush=True)

        if "scan" in plan:
            code = run([sys.executable, "scan.py", "--out", "data.json", "--html", "index.html",
                        "--status", "scan_status.json"], SCAN_TIMEOUT)
            scan_ok = code == 0
            if scan_ok:
                state["last_scan_refresh_ts"] = int(now)
                print("[scan] 直接刷新成功", flush=True)
            else:
                print(f"[scan] 直接刷新失败 rc={code}", flush=True)

        state["last_hist_ok"] = hist_ok
        state["last_scan_ok"] = scan_ok
        state["last_plan"] = plan
        return 0
    finally:
        state["last_check_at"] = datetime.now(BJ).isoformat(timespec="seconds")
        state["last_scan_age_min"] = round(scan_age, 1) if scan_age is not None else None
        state["last_history_age_min"] = round(hist_age, 1) if hist_age is not None else None
        state["last_dispatch"] = False  # 已改为直接执行，不再 workflow_dispatch
        if not args.dry_run:
            try:
                STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
            except Exception as e:  # noqa: BLE001 - 状态写盘失败不能再抛，否则工作流直接红
                print(f"[watchdog] 状态写入失败: {e}", flush=True)


if __name__ == "__main__":
    sys.exit(main())