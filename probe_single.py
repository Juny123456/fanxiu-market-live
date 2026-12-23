# rerun
import urllib.request, urllib.parse, re, time, json
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
BASE = 'https://steamcommunity.com'
urls = [
 ('search_sunfire', BASE + '/market/search?appid=3301840&q=' + urllib.parse.quote('日曜砂') + '&l=schinese'),
 ('search_primordial', BASE + '/market/search?appid=3301840&q=' + urllib.parse.quote('混元砂') + '&l=schinese'),
 ('search_catalyst', BASE + '/market/search?appid=3301840&q=' + urllib.parse.quote('玄品灵核') + '&l=schinese'),
 ('search_weapon_core', BASE + '/market/search?appid=3301840&q=' + urllib.parse.quote('武器进芯') + '&l=schinese'),
 ('listing_sunfire', BASE + '/market/listings/3301840/' + urllib.parse.quote('Sunfire Tempering Sand') + '?l=schinese'),
 ('listing_primordial', BASE + '/market/listings/3301840/' + urllib.parse.quote('Primordial Tempering Sand') + '?l=schinese'),
 ('listing_catalyst', BASE + '/market/listings/3301840/' + urllib.parse.quote('Perfect Catalyst') + '?l=schinese'),
 ('listing_weapon_core', BASE + '/market/listings/3301840/' + urllib.parse.quote('Weapon Advanced Spirit Core') + '?l=schinese'),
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
    if label.startswith('listing_'):
        open('probe_' + label + '.html', 'w', encoding='utf-8').write(text)
    out.append({'label': label, 'url': url, 'status': status, 'len': len(text), 'has_steam_item': 'steam_item' in text, 'has_market_listing': 'market_listing' in text, 'has_yen': '¥' in text, 'has_no_listings_cn': '没有' in text})
with open('probe_single_out.json', 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=2))
