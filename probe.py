import json, re, urllib.request, urllib.parse, time

BASE = 'https://steamcommunity.com'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
HEAD = {'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9'}
out = {}
hash_name = 'Void Spirit Crystal'
url = BASE + '/market/listings/3301840/' + urllib.parse.quote(hash_name, safe='') + '?l=schinese&currency=23'
try:
    req = urllib.request.Request(url, headers=HEAD)
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode('utf-8', 'replace')
    out['listing_status'] = 'ok'
    out['listing_len'] = len(body)
    m = re.search(r'Market_LoadOrderSpread\(\s*(\d+)', body) or re.search(r'item_nameid[^0-9]{0,30}(\d+)', body)
    out['item_nameid'] = m.group(1) if m else None
    if m:
        hu = BASE + '/market/itemordershistogram?' + urllib.parse.urlencode({'country': 'CN', 'language': 'schinese', 'currency': 23, 'item_nameid': m.group(1), 'two_factor': 0})
        req = urllib.request.Request(hu, headers={**HEAD, 'Accept': 'application/json, text/plain, */*', 'Referer': url})
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode('utf-8', 'replace')
        out['histogram_raw_head'] = raw[:500]
        try:
            h = json.loads(raw)
            out['histogram_keys'] = sorted(h.keys())
            out['highest_buy_order'] = h.get('highest_buy_order')
            out['lowest_sell_order'] = h.get('lowest_sell_order')
            out['buy_order_graph'] = h.get('buy_order_graph', [])[:5]
            out['sell_order_graph'] = h.get('sell_order_graph', [])[:5]
        except Exception as e:
            out['histogram_parse_error'] = repr(e)
except Exception as e:
    out['error'] = repr(e)
with open('probe.json', 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
