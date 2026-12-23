import urllib.request, urllib.parse, json, time, gzip, base64, sys
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
def call(params, extra="", cookie="", count=30):
    p=dict(params); p["start"]=0; p["count"]=count
    qp=json.dumps([p], ensure_ascii=False, separators=(",",":"))
    url="https://steamcommunity.com/market/actions?"+urllib.parse.urlencode({"q":"Search","qp":qp})+extra
    h={"User-Agent":UA,"Accept":"application/json, text/plain, */*","x-valve-request-type":"queryAction","Accept-Language":"zh-CN,zh;q=0.9"}
    if cookie: h["Cookie"]=cookie
    req=urllib.request.Request(url,headers=h)
    with urllib.request.urlopen(req,timeout=30) as r:
        raw=r.read().decode("utf-8","replace")
        try: d=json.loads(raw)
        except Exception as e: return {"http":r.status,"err":str(e),"raw":raw[:200]}
    return d
base={"appid":3301840,"filters":{},"price":{"eCurrency":1},"accessoryFilters":{}}
price23=dict(base); price23["price"]={"eCurrency":23}
variants=[
 ("A_l", base, "&l=schinese", "", 30),
 ("B_cookie", base, "&l=schinese", "Steam_Language=schinese; steamCountry=CN%7C00000000000000000000000000000000; timezoneName=Asia%2FShanghai", 30),
 ("C_query", price23, "&l=schinese&cc=CN&country=CN&currency=23", "", 30),
 ("D_count100", base, "&l=schinese", "", 100),
 ("E_both", price23, "&l=schinese&cc=CN&country=CN&currency=23", "Steam_Language=schinese; timezoneName=Asia%2FShanghai", 30),
]
out=[]
for name,params,extra,cookie,count in variants:
    try:
        d=call(params,extra,cookie,count)
        data=d.get("data",{}) if isinstance(d,dict) else {}
        res=data.get("results") or []
        first=res[0] if res else {}
        ad=first.get("asset_description",{})
        out.append({"variant":name,"total":data.get("total_count"),"n":len(res),"eCurrency":first.get("eCurrency"),"price":first.get("strMinSellSubtotal"),"name":ad.get("name"),"type":ad.get("type"),"hash":first.get("strHash"),"keys":list(d.keys()) if isinstance(d,dict) else str(type(d))})
        print(name, out[-1], flush=True)
    except Exception as e:
        out.append({"variant":name,"error":repr(e)})
        print(name,"ERR",repr(e),flush=True)
    time.sleep(0.5)
open("probe2.json","w",encoding="utf-8").write(json.dumps(out,ensure_ascii=False,indent=1))
