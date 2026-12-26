import json, time, random, urllib.request, urllib.parse, urllib.error

BASE = 'https://steamcommunity.com'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
H = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Accept-Language': 'zh-CN,zh;q=0.9', 'x-valve-request-type': 'queryAction', 'Referer': BASE + '/market/search?appid=3301840&l=schinese'}

def get_json(url):
    req = urllib.request.Request(url, headers=H)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

D = json.load(open('data.json', encoding='utf-8'))
items = D['items']
out = []; errors = []
for i, x in enumerate(items):
    qp = urllib.parse.quote(json.dumps([3301840, x.get('market_hash_name') or x['hash_name']], ensure_ascii=False, separators=(',', ':')), safe='')
    url = BASE + '/market/orderbook?q=Load&qp=' + qp
    ok = False
    for attempt in range(3):
        try:
            d = get_json(url)
            rec = {'name': x['name'], 'hash_name': x.get('market_hash_name') or x['hash_name'], 'type': x.get('type'), 'category': x.get('category'), 'price': x.get('price'), 'price_cents': x.get('price_cents'), 'price_usd': x.get('price_usd'), 'listings': x.get('listings'), 'resp': d}
            out.append(rec); ok = True; break
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                time.sleep(8 + attempt * 10)
            else:
                errors.append({'i': i, 'name': x['name'], 'err': repr(e)}); break
        except Exception as e:
            errors.append({'i': i, 'name': x['name'], 'err': repr(e)}); break
    if not ok and not errors:
        errors.append({'i': i, 'name': x['name'], 'err': 'throttled after retries'})
    if i % 60 == 0: print(i + 1, '/', len(items), x['name'], 'OK' if ok else 'ERR', 'books', len(out), 'errs', len(errors), flush=True)
    time.sleep(random.uniform(0.22, 0.32))

res = {'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S+08:00', time.gmtime(time.time() + 8 * 3600)), 'data_at': D.get('generated_at'), 'n': len(out), 'total': len(items), 'books': out, 'errors': errors}
open('probe3.json', 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, separators=(',', ':')))
print('DONE', len(out), 'errors', len(errors), flush=True)
