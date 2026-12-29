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
