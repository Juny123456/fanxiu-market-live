import json, urllib.request, urllib.parse, time, random

BASE = 'https://steamcommunity.com'
params = {
    'appid': 3301840,
    'filters': {},
    'price': {'eCurrency': 1},
    'accessoryFilters': {},
    'start': 0,
    'count': 5,
    'sort': 1,
    'direction': 1,
}
qp = json.dumps([params], ensure_ascii=False, separators=(',', ':'))
url = BASE + '/market/actions?' + urllib.parse.urlencode({'q': 'Search', 'qp': qp}) + '&l=schinese'
headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'zh-CN,zh;q=0.9',
    'x-valve-request-type': 'queryAction',
    'Referer': BASE + '/market/search?appid=3301840&l=schinese',
}
last = None
for attempt in range(4):
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
        break
    except Exception as e:
        last = repr(e)
        time.sleep(8)
else:
    raise SystemExit('probe failed: ' + str(last))
results = (data.get('data') or {}).get('results') or []
out = {'keys': sorted(results[0].keys()) if results else [], 'results': results[:2]}
with open('probe.json', 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print('keys:', out['keys'])
