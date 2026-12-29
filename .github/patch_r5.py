#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第五轮一次性补丁：pct=0 分位文案特判 + 移除 raw.githubusercontent 备用源（PNA 拦截） + 同步 README。"""
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "template.html"
README = Path(__file__).resolve().parents[1] / "README.md"

OLD_TIP = "      var tip = '当前价比近30日 ' + p + '% 的成交日均价还低（比 ' + p + '% 的成交日便宜）；样本：30日成交 ' + (it.hist.v30 || 0) + ' 笔';"
NEW_TIP = ("      var tip = p === 0\n"
           "        ? '当前价高于近30日全部成交日的日均价（0% 的成交日比当前便宜，属30日高位）；样本：30日成交 ' + (it.hist.v30 || 0) + ' 笔'\n"
           "        : '当前价不高于近30日 ' + p + '% 的成交日的日均价（比 ' + p + '% 的成交日便宜）；样本：30日成交 ' + (it.hist.v30 || 0) + ' 笔';")

OLD_LIVE = ("    return [\n"
            "      'https://fastly.jsdelivr.net/gh/Juny123456/fanxiu-market-live@main/data.json?ts=' + ts,\n"
            "      'https://raw.githubusercontent.com/Juny123456/fanxiu-market-live/main/data.json?ts=' + ts\n"
            "    ];")
NEW_LIVE = ("    return [\n"
            "      'https://fastly.jsdelivr.net/gh/Juny123456/fanxiu-market-live@main/data.json?ts=' + ts\n"
            "    ];")

README_OLD_1 = "就用内置 `GITHUB_TOKEN` 调 `workflow_dispatch` 补发触发 `scan.yml` / `history.yml`。补发带冷却（挂单 60 分钟、历史 90 分钟），避免同一旧快照反复堆叠排队；冷却与最近检查时间记在 `watchdog_state.json`。看门狗只在文件被推到 main 后才会被 Actions 调度，也可手动 Run workflow 自测。"
README_NEW_1 = "就**在本工作流内直接执行 `scan.py` / `history.py` 并把结果提交回 main**（不再用 `workflow_dispatch`——GitHub 默认不允许内置 GITHUB_TOKEN 创建新的 workflow run，旧方案在真实仓库里从未触发）。成功后记录冷却时间（挂单 60 分钟、历史 90 分钟）到 `watchdog_state.json`；失败不记冷却，下轮重试。看门狗工作流在 `watchdog_check.py` / `watchdog.yml` 被推送到 main 时也会立即触发一次。"
README_OLD_2 = "| `.github/workflows/watchdog.yml` | 新鲜度看门狗：过期补发触发 scan / history 工作流 |"
README_NEW_2 = "| `.github/workflows/watchdog.yml` | 新鲜度看门狗：过期时在自身工作流内直接执行 scan / history 并提交 |"
README_OLD_3 = "| `watchdog_check.py` | 看门狗判定逻辑：读快照时间戳、按阈值与冷却决定是否补发，写 `watchdog_state.json` |"
README_NEW_3 = "| `watchdog_check.py` | 看门狗判定与执行：读快照时间戳、按阈值与冷却直接跑 `scan.py`/`history.py`，写 `watchdog_state.json` |"
README_OLD_4 = "- 看门狗补发依赖 Actions 内置 `GITHUB_TOKEN`（`actions: write` 权限）；若仓库关闭了 Actions、内置令牌被降权，或 watchdog 工作流本身漏排，兜底同样不会生效。"
README_NEW_4 = "- 看门狗直接刷新只依赖 `contents: write`；若仓库关闭了 Actions 或 watchdog 工作流本身漏排，兜底仍不会生效。若 Steam 返回 5xx/429，`watchdog_check.py` 会如实记录失败并等下轮重试（不写冷却）。"
README_OLD_5 = "- 历史窗口以摘要生成时间为终点；`fetched_at` 旧于 24 小时以上的条目，其 30 日信号可能滞后于最新行情，页面 tooltip 会注明成交笔数。"
README_NEW_5 = "- 历史窗口以摘要生成时间为终点；`fetched_at` 旧于 24 小时以上的条目，页面会标红色「成交旧」并退出折价/溢价/可靠排序（tooltip 显示刷新时间）。\n- 页面实时刷新只走 jsdelivr 主源（`data.json`）；raw.githubusercontent 备用源已移除（浏览器 Private Network Access 会拦它并刷控制台报错）。\n- 30 日分位 tooltip：pct=0 明确写“高于近30日全部成交日均价（属30日高位）”，pct=100 写“不高于全部成交日均价（比100%成交日便宜）”。"


def patch_readme() -> None:
    r = README.read_text(encoding="utf-8")
    for old, new in ((README_OLD_1, README_NEW_1), (README_OLD_2, README_NEW_2), (README_OLD_3, README_NEW_3),
                     (README_OLD_4, README_NEW_4), (README_OLD_5, README_NEW_5)):
        if old in r:
            r = r.replace(old, new)
    README.write_text(r, encoding="utf-8")
    print("[ok] README patched")


def main() -> int:
    t = TEMPLATE.read_text(encoding="utf-8")
    changed = 0
    for old, new, name in ((OLD_TIP, NEW_TIP, "tip"), (OLD_LIVE, NEW_LIVE, "liveUrls")):
        n = t.count(old)
        if n > 1:
            raise SystemExit(f"{name}: expected <=1 occurrence, got {n}")
        if n == 1:
            t = t.replace(old, new)
            changed += 1
        else:
            print(f"[skip] {name} already patched")
    if "raw.githubusercontent.com/Juny123456/fanxiu-market-live" in t:
        raise SystemExit("raw fallback still present")
    TEMPLATE.write_text(t, encoding="utf-8")
    if "workflow_dispatch` 补发" in README.read_text(encoding="utf-8"):
        patch_readme()
    print(f"[ok] template patched, sections changed={changed}, bytes={len(t.encode())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
