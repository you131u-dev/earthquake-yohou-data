import json, urllib.parse, urllib.request
from datetime import date
URL="https://www.data.jma.go.jp/eqdb/data/shindo/api/"
BASE="https://www.data.jma.go.jp/eqdb/data/shindo/"
def get(url, data=None):
    req=urllib.request.Request(url,data=data,headers={"User-Agent":"Mozilla/5.0","Content-Type":"application/x-www-form-urlencoded"})
    return urllib.request.urlopen(req,timeout=90).read()
js=get(BASE+"assets/index.js").decode("utf-8","replace")
for marker in ["const ee=","G={epi:","n={10:"]:
    p=js.find(marker)
    print("JS_CONTEXT",marker,p,js[max(0,p-200):p+1800] if p>=0 else "")
for path in ["js/city.json","js/station.json"]:
    try:
        raw=get(BASE+path)
        print("DATA_FILE",path,"bytes",len(raw),"sample",raw[:1500].decode("utf-8","replace"))
    except Exception as e: print("DATA_ERROR",path,repr(e))
end=date(2026,12,27); start=date(2016,12,27)
for pref in ["10","35"]:
    fields=[
      ("mode","search"),("dateTimeF[]",start.isoformat()),("dateTimeF[]","00:00"),
      ("dateTimeT[]",end.isoformat()),("dateTimeT[]","23:59"),
      ("mag[]","0.0"),("mag[]","9.9"),("dep[]","000"),("dep[]","999"),
      ("epi[]","99"),("pref[]",pref),("city[]","99"),("station[]","99"),
      ("obsInt","A"),("maxInt","1"),("additionalC","true"),
      ("Sort","S0"),("Comp","C0"),("seisCount","false"),("observed","false")]
    payload=json.loads(get(URL,urllib.parse.urlencode(fields).encode()))
    res=payload.get("res")
    print("PREF_RESULT",pref,"type",type(res).__name__,"len",len(res) if isinstance(res,list) else str(res)[:3000])
    if isinstance(res,list):
        print("PREF_SAMPLE",pref,json.dumps(res[:5],ensure_ascii=False))
        print("PREF_LAST",pref,json.dumps(res[-3:],ensure_ascii=False))
        print("PREF_MAXS",pref,sorted(set(str(x.get("maxS")) for x in res)))
