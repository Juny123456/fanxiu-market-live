#!/usr/bin/env python3
from pathlib import Path
p = Path("scan.py")
s = p.read_text(encoding="utf-8")
repls = [
('                    "price_usd": usd,\n                    "listings": int(r.get("cSellOrders") or 0),\n                    "e_currency": r.get("eCurrency"),',
 '                    "price_usd": usd,\n                    "listings": int(r.get("cSellOrders") or 0),\n                    "buy_order_count": int(r.get("cBuyOrders") or 0),\n                    "e_currency": r.get("eCurrency"),'),
('            "price_usd": round(it["price_usd"], 2),\n            "listings": it["listings"],\n            "unit": unit,',
 '            "price_usd": round(it["price_usd"], 2),\n            "listings": it["listings"],\n            "buy_order_count": int(it.get("buy_order_count") or 0),\n            "unit": unit,'),
]
for old, new in repls:
    if new in s:
        continue
    if old not in s:
        raise SystemExit("pattern not found:\n" + old)
    s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8")
print("patched scan.py buy_order_count")
