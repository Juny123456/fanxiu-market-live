import json, re, urllib.request, urllib.parse

BASE = 'https://steamcommunity.com'
HEAD = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36', 'Accept-Language': 'zh-CN,zh;q=0.9'}
out = {}
hash_name = 'Void Spirit Crystal'
url = BASE + '/market/listings/3301840/' + urllib.parse.quote(hash_name, safe='') + '?l=schinese&currency=23'
req = urllib.request.Request(url, headers=HEAD)
with urllib.request.urlopen(req, timeout=30) as r:
    body = r.read().decode('utf-8', 'replace')
out['listing_len'] = len(body)
for pat in ['item_nameid', 'itemNameId', 'orderbook', 'OrderBook', 'buy_order', 'buyOrder', 'highest_buy', 'lowest_sell', 'Market_LoadOrderSpread', 'strMinSell', 'cBuyOrders', 'market/actions', 'itemordershistogram']:
    idxs = [m.start() for m in re.finditer(re.escape(pat), body, re.I)][:5]
    out[pat] = [body[max(0, i-160):i+260] for i in idxs]
out['scripts'] = re.findall(r'<script[^>]+src="([^"]+)"', body)[-8:]
out['links'] = [x for x in re.findall(r'https?[^"\'<> ]+', body) if 'market' in x][:8]
with open('probe.json', 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print('done', len(body))
