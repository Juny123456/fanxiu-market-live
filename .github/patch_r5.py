#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第五轮一次性补丁：pct=0 分位文案特判 + 移除 raw.githubusercontent 备用源（PNA 拦截）。"""
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "template.html"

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
    print(f"[ok] template patched, sections changed={changed}, bytes={len(t.encode())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
# trigger re-run after workflow registration
