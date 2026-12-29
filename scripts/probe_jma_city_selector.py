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
