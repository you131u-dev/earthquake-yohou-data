import re
import urllib.request
from urllib.parse import urljoin

BASE = "https://www.data.jma.go.jp/eqdb/data/shindo/"
def get(url):
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
    with urllib.request.urlopen(req,timeout=45) as r:
        return r.read().decode("utf-8","replace")

html=get(BASE+"index.html")
print("HTML_HEAD",html[:5000])
scripts=re.findall(r'<script[^>]+src=["\']([^"\']+)',html,re.I)
styles=re.findall(r'<(?:link|script)[^>]+(?:href|src)=["\']([^"\']+)',html,re.I)
print("ASSETS",scripts)
for data_path in ["js/city.json","js/station.json","js/epi.json"]:
    try:
        raw=get(urljoin(BASE,data_path))
        print("DATA_FILE",data_path,"length",len(raw),"head",raw[:1800])
        import json
        obj=json.loads(raw)
        print("DATA_TYPE",data_path,type(obj).__name__,"length",len(obj) if hasattr(obj,"__len__") else None)
        if isinstance(obj,dict):
            print("DATA_KEYS",data_path,list(obj.keys())[:10])
            for k,v in list(obj.items())[:3]: print("DATA_SAMPLE",data_path,k,str(v)[:500])
        elif isinstance(obj,list):
            for v in obj[:5]: print("DATA_SAMPLE",data_path,str(v)[:500])
    except Exception as e: print("DATA_ERROR",data_path,repr(e))
# Probe city-specific API behavior for representative cities.
import json, urllib.parse
from datetime import date, timedelta
from urllib.request import Request, urlopen
city_data=json.loads(get(urljoin(BASE,"js/city.json")))
for term,pref in [("札幌豊平区","10"),("釧路市","10"),("青葉区","22"),("新宿区","35"),("北区","52"),("那覇市","80")]:
    matches=[item for item in city_data if term in item["name"]]
    print("CITY_MATCH",term,matches[:8])
    if not matches: continue
    item=matches[0]
    code=item["code"]
    pref=code[:2]
    end=date(2026,12,27)
    start=end-timedelta(days=3652)
    fields=[
      ("mode","search"),
      ("dateTimeF[]",start.isoformat()),("dateTimeF[]","00:00"),
      ("dateTimeT[]",end.isoformat()),("dateTimeT[]","23:59"),
      ("mag[]","0.0"),("mag[]","9.9"),("dep[]","000"),("dep[]","999"),
      ("epi[]","99"),("pref[]",pref),("city[]",code),("station[]","99"),
      ("obsInt","A"),("maxInt","1"),("additionalC","true"),
      ("Sort","S0"),("Comp","C0"),("seisCount","false"),("observed","false")]
    req=Request(BASE+"api/",data=urllib.parse.urlencode(fields).encode(),
       headers={"User-Agent":"EarthquakeYohouLab/1.0","Content-Type":"application/x-www-form-urlencoded"})
    try:
      with urlopen(req,timeout=90) as response: payload=json.loads(response.read().decode())
      rows=payload.get("res")
      print("CITY_QUERY",term,code,pref,"type",type(rows).__name__,"count",len(rows) if isinstance(rows,list) else rows)
      if isinstance(rows,list): print("CITY_EVENTS",term,json.dumps(rows[:5],ensure_ascii=False))
      else: print("CITY_RESPONSE",term,str(payload)[:1000])
    except Exception as e: print("CITY_QUERY_ERROR",term,repr(e))
for asset in scripts:
    url=urljoin(BASE,asset)
    try:
        js=get(url)
        print("JS_ASSET",url,"length",len(js))
        # print occurrences around likely selector data and city JSON names
        patterns=[r"city.{0,30}(?:json|\.js)",r"city\[\]",r"pref\[\]",r"station\[\]",
                  r"10100",r"1010440",r"cityList",r"prefList",r"municipality",r"市区町村"]
        for pat in patterns:
            hits=list(re.finditer(pat,js,re.I))
            for m in hits[:5]:
                print("JS_MATCH",pat,js[max(0,m.start()-250):min(len(js),m.end()+650)].replace("\n"," ")[:1200])
        # list referenced json/csv/tsv files
        refs=sorted(set(re.findall(r'["\']([^"\']+\.(?:json|csv|txt|js))["\']',js,re.I)))
        print("DATA_REFS",refs[:150])
    except Exception as e: print("JS_ERROR",url,repr(e))
