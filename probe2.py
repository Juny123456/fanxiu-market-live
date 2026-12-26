import json, re, time, random, urllib.request, urllib.parse

BASE = 'https://steamcommunity.com'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
HEAD = {'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9'}
RELEVANT = ['焚金诀','赤傀术','蚀骨诀','归元功','护体功','噬灵诀','万象诀','破妄诀','寒锋诀','会心诀','凝神功','长春功','炎壤功','淬金功','虚天灵晶','洗灵石','本源器髓','悟性箱','妖丹','60级']

def get_json(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={**HEAD, 'Accept': 'application/json, text/plain, */*', 'x-valve-request-type': 'queryAction', 'Referer': BASE + '/market/search?appid=3301840&l=schinese'})
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.load(r)
        except Exception as e:
            print('retry json', i, repr(e), flush=True); time.sleep(5)
    raise RuntimeError('json failed')

def get_text(url, tries=2):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=HEAD)
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read().decode('utf-8', 'replace')
        except Exception as e:
            print('retry html', i, repr(e), flush=True); time.sleep(4)
    return ''

items = {}
start = 0
while True:
    params = {'appid': 3301840, 'filters': {}, 'price': {'eCurrency': 1}, 'accessoryFilters': {}, 'start': start, 'count': 100, 'sort': 1, 'direction': 1}
    qp = json.dumps([params], ensure_ascii=False, separators=(',', ':'))
    url = BASE + '/market/actions?' + urllib.parse.urlencode({'q': 'Search', 'qp': qp}) + '&l=schinese'
    d = get_json(url).get('data') or {}; rs = d.get('results') or []
    for r in rs:
        desc = r.get('asset_description') or {}
        h = str(r.get('strHash') or desc.get('market_hash_name') or '').strip()
        name = str(desc.get('name') or h).strip()
        if not h: continue
        m = re.search(r'([0-9]+(?:\.[0-9]+)?)', str(r.get('strMinSellSubtotal') or ''))
        c = int(r.get('cBuyOrders') or 0)
        usd = float(m.group(1)) if m else 0
        if c > 0 and (usd >= 0.35 or any(k in name for k in RELEVANT)):
            items[h] = {'hash_name': h, 'name': name, 'type': str(desc.get('type') or ''), 'ask_sub_usd': usd, 'cBuyOrders': c, 'cSellOrders': int(r.get('cSellOrders') or 0)}
    start += len(rs)
    print('page', start, 'selected', len(items), flush=True)
    if not rs or start >= int(d.get('total_count') or 0): break
    time.sleep(random.uniform(0.8, 1.2))

cands = sorted(items.values(), key=lambda x: (-x['ask_sub_usd'], -x['cBuyOrders']))
print('targets', len(cands), flush=True)
out = []
for i, it in enumerate(cands):
    url = BASE + '/market/listings/3301840/' + urllib.parse.quote(it['hash_name'], safe='') + '?l=schinese&currency=23'
    body = get_text(url)
    flat = body.replace('\\"', '"')
    def ain(pat):
        m = re.search(pat, flat)
        return int(m.group(1)) if m else None
    max_buy = ain(r'amtMaxBuyOrder"\s*:\s*(\d+)')
    min_sell = ain(r'amtMinSellOrder"\s*:\s*(\d+)')
    cb = ain(r'cBuyOrders"\s*:\s*(\d+)')
    cs = ain(r'cSellOrders"\s*:\s*(\d+)')
    mb = re.search(r'rgCompactBuyOrders"\s*:\s*\[([^\]]*)\]', flat)
    ms = re.search(r'rgCompactSellOrders"\s*:\s*\[([^\]]*)\]', flat)
    def nums(m): return [int(x) for x in re.findall(r'\d+', m.group(1))] if m else []
    rec = dict(it); rec.update({'max_buy_usd_cents': max_buy, 'min_sell_usd_cents': min_sell, 'buy_count_page': cb, 'sell_count_page': cs, 'buy_levels': nums(mb)[:20], 'sell_levels': nums(ms)[:20], 'ok': bool(max_buy is not None and min_sell is not None)})
    out.append(rec)
    if i % 25 == 0: print('books', i + 1, '/', len(cands), it['name'], max_buy, min_sell, flush=True)
    time.sleep(random.uniform(0.45, 0.75))

res = {'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S+08:00', time.gmtime(time.time() + 8 * 3600)), 'total_items': len(items), 'targets': len(cands), 'books': out}
with open('probe2.json', 'w', encoding='utf-8') as f: json.dump(res, f, ensure_ascii=False, indent=1)
print('DONE', len(out), flush=True)
