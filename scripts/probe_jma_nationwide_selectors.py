import json, re, urllib.request
from pathlib import Path
URL="https://www.data.jma.go.jp/eqdb/data/shindo/index.html"
JS="https://www.data.jma.go.jp/eqdb/data/shindo/assets/index.js"
def get(url):
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
    return urllib.request.urlopen(req,timeout=60).read()
html=get(URL).decode("utf-8","replace")
js=get(JS).decode("utf-8","replace")
Path("/tmp/jma-index.html").write_text(html)
Path("/tmp/jma-index.js").write_text(js)
for label,source in [("HTML",html),("JS",js)]:
    print("SOURCE",label,"LEN",len(source))
    for term in ["pref[]","city[]","station[]","obsInt","北海道","東京都","札幌市"]:
        matches=list(re.finditer(re.escape(term),source))
        print("TERM",term,"COUNT",len(matches))
        for m in matches[:3]:
            print(source[max(0,m.start()-350):m.start()+650].replace("\\n"," ")[:1000])
# Show likely prefecture/city option declarations and their labels/values.
for pat in [r'<option[^>]*>[^<]*(?:北海道|東京都)[^<]*</option>',r'.{0,120}(?:北海道|東京都).{0,180}']:
    vals=re.findall(pat,html)
    print("HTML_OPTIONS",pat,vals[:30])
