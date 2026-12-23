# trigger2
import urllib.request, urllib.parse, re, time, json
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
BASE = 'https://steamcommunity.com'
urls = [
 ('search_sunfire', BASE + '/market/search?appid=3301840&q=' + urllib.parse.quote('日曜砂') + '&l=schinese'),
 ('search_primordial', BASE + '/market/search?appid=3301840&q=' + urllib.parse.quote('混元砂') + '&l=schinese'),
 ('search_catalyst', BASE + '/market/search?appid=3301840&q=' + urllib.parse.quote('玄品灵核') + '&l=schinese'),
 ('search_weapon_core', BASE + '/market/search?appid=3301840&q=' + urllib.parse.quote('武器进芯') + '&l=schinese'),
 ('listing_sunfire', BASE + '/market/listings/3301840/' + urllib.parse.quote('Sunfire Tempering Sand')),
 ('listing_primordial', BASE + '/market/listings/3301840/' + urllib.parse.quote('Primordial Tempering Sand')),
 ('listing_catalyst', BASE + '/market/listings/3301840/' + urllib.parse.quote('Perfect Catalyst')),
 ('listing_weapon_core', BASE + '/market/listings/3301840/' + urllib.parse.quote('Weapon Advanced Spirit Core')),
]
out = []
for label, url in urls:
    time.sleep(1.2)
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9'})
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
            text = raw.decode('utf-8', 'replace')
            status = resp.status
    except Exception as e:
        out.append({'label': label, 'url': url, 'error': repr(e)})
        continue
    prices = [re.sub(r'<[^>]+>', ' ', x).strip() for x in re.findall(r'<span[^>]*class="market_listing_price[^\"]*"[^>]*>(.*?)</span>', text, re.S)][:6]
    rows = text.count('market_listing_row_link')
    no_listing = ('There are currently no listings' in text) or ('目前没有该物品的出售信息' in text) or ('no listings' in text.lower())
    out.append({'label': label, 'url': url, 'status': status, 'len': len(text), 'rows': rows, 'prices': prices, 'no_listing': no_listing, 'title': (re.search(r'<title>(.*?)</title>', text, re.S).group(1).strip() if re.search(r'<title>(.*?)</title>', text, re.S) else '')})
with open('probe_single_out.json', 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=2))
