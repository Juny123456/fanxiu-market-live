import json, time, random, urllib.request, urllib.parse

BASE = 'https://steamcommunity.com'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
H = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Accept-Language': 'zh-CN,zh;q=0.9', 'x-valve-request-type': 'queryAction', 'Referer': BASE + '/market/search?appid=3301840&l=schinese'}

def get_json(url):
    req = urllib.request.Request(url, headers=H)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

D = json.load(open('data.json', encoding='utf-8'))
items = sorted(D['items'], key=lambda x: -(x.get('price') or 0))[:80]
out = []; errors = []
for i, x in enumerate(items):
    qp = urllib.parse.quote(json.dumps([3301840, x['hash_name']], ensure_ascii=False, separators=(',', ':')), safe='')
    url = BASE + '/market/orderbook?q=Load&qp=' + qp
    try:
        d = get_json(url)
        rec = {'name': x['name'], 'hash_name': x['hash_name'], 'ask_cny': x.get('price'), 'resp': d}
        out.append(rec)
    except Exception as e:
        errors.append({'i': i, 'name': x['name'], 'err': repr(e)})
        print('ERR', i, x['name'], repr(e), flush=True)
        if len(errors) >= 5: break
    if i % 10 == 0: print(i + 1, x['name'], 'OK' if not errors or errors[-1]['i'] != i else 'ERR', flush=True)
    time.sleep(random.uniform(0.45, 0.75))

res = {'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S+08:00', time.gmtime(time.time() + 8 * 3600)), 'data_at': D.get('generated_at'), 'n': len(out), 'books': out, 'errors': errors}
open('probe3.json', 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
print('DONE', len(out), 'errors', len(errors), flush=True)
