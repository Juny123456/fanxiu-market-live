import json, re, time, random, urllib.request, urllib.parse

BASE = 'https://steamcommunity.com'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
HEAD = {'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9'}
RELEVANT = ['焚金诀十','焚金诀十一','焚金诀十二','赤傀术十','赤傀术十一','蚀骨诀九','蚀骨诀十','蚀骨诀十一','蚀骨诀十二','归元功十','归元功十一','归元功十二','虚天灵晶','洗灵石','悟性箱','锋魄妖丹','血魄妖丹','岩魄妖丹','105级先天箱','105级完美箱']

def get_text(url):
    req = urllib.request.Request(url, headers=HEAD)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode('utf-8', 'replace')

D = json.load(open('data.json', encoding='utf-8'))
top = sorted(D['items'], key=lambda x: -(x.get('price') or 0))[:25]
sel = {x['hash_name']: x for x in top}
for x in D['items']:
    if any(k in x['name'] for k in RELEVANT): sel[x['hash_name']] = x
items = sorted(sel.values(), key=lambda x: -(x.get('price') or 0))
print('data', D.get('generated_at'), 'targets', len(items), flush=True)

out = []; errors = []
for i, x in enumerate(items):
    url = BASE + '/market/listings/3301840/' + urllib.parse.quote(x['hash_name'], safe='') + '?l=schinese&currency=23'
    try:
        body = get_text(url)
    except Exception as e:
        errors.append({'i': i, 'name': x['name'], 'err': repr(e), 'url': url})
        print('ERR', i, x['name'], repr(e), flush=True)
        if len(errors) >= 5: print('too many errors, stop', flush=True); break
        time.sleep(4); continue
    flat = body.replace('\\"', '"')
    def ain(pat):
        m = re.search(pat, flat); return int(m.group(1)) if m else None
    mb = re.search(r'rgCompactBuyOrders"\s*:\s*\[([^\]]*)\]', flat)
    ms = re.search(r'rgCompactSellOrders"\s*:\s*\[([^\]]*)\]', flat)
    def nums(m): return [int(t) for t in re.findall(r'\d+', m.group(1))] if m else []
    rec = {'name': x['name'], 'hash_name': x['hash_name'], 'ask_cny': x.get('price'), 'ask_sub_usd': x.get('price_usd'), 'listings': x.get('listings'), 'max_buy_usd_cents': ain(r'amtMaxBuyOrder"\s*:\s*(\d+)'), 'min_sell_usd_cents': ain(r'amtMinSellOrder"\s*:\s*(\d+)'), 'cBuyOrders': ain(r'cBuyOrders"\s*:\s*(\d+)'), 'cSellOrders': ain(r'cSellOrders"\s*:\s*(\d+)'), 'buy_levels': nums(mb)[:16], 'sell_levels': nums(ms)[:16]}
    out.append(rec)
    if i % 10 == 0: print(i + 1, x['name'], rec['max_buy_usd_cents'], rec['min_sell_usd_cents'], flush=True)
    time.sleep(random.uniform(0.9, 1.3))

res = {'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S+08:00', time.gmtime(time.time() + 8 * 3600)), 'data_at': D.get('generated_at'), 'targets': len(items), 'books': out, 'errors': errors}
open('probe3.json', 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
print('DONE', len(out), 'errors', len(errors), flush=True)
