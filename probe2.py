import json, re, time, random, urllib.request, urllib.parse

BASE = 'https://steamcommunity.com'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
HEAD = {'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9'}
RELEVANT = ['焚金诀','赤傀术','蚀骨诀','归元功','护体功','噬灵诀','万象诀','破妄诀','寒锋诀','会心诀','凝神功','长春功','炎壤功','淬金功','虚天灵晶','洗灵石','本源器髓','悟性箱','妖丹','60级']

def get_text(url, tries=2):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=HEAD)
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read().decode('utf-8', 'replace')
        except Exception as e:
            print('retry html', i, repr(e), flush=True); time.sleep(4)
    return ''

D = json.load(open('data.json', encoding='utf-8'))
items = []
for x in D['items']:
    if x.get('price', 0) >= 1.5 or any(k in x['name'] for k in RELEVANT):
        items.append({'hash_name': x['hash_name'], 'name': x['name'], 'type': x.get('type', ''), 'ask_cny': x.get('price'), 'ask_sub_usd': x.get('price_usd'), 'listings': x.get('listings'), 'category': x.get('category')})
items.sort(key=lambda x: (-(x['ask_cny'] or 0), x['name']))
print('data', D.get('generated_at'), 'targets', len(items), flush=True)
out = []
for i, it in enumerate(items):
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
    if i % 20 == 0: print('books', i + 1, '/', len(items), it['name'], max_buy, min_sell, flush=True)
    time.sleep(random.uniform(0.45, 0.75))

res = {'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S+08:00', time.gmtime(time.time() + 8 * 3600)), 'data_at': D.get('generated_at'), 'targets': len(items), 'books': out}
with open('probe2.json', 'w', encoding='utf-8') as f: json.dump(res, f, ensure_ascii=False, indent=1)
print('DONE', len(out), flush=True)
