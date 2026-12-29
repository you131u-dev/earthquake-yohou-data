#!/usr/bin/env python3
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.parse import urljoin

URL="https://terras.gsi.go.jp/pos_main.php"
class Parser(HTMLParser):
    def __init__(self):
        super().__init__(); self.select=None; self.option=None; self.selects=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="select":
            self.select={"name":a.get("name"),"options":[]}; self.selects.append(self.select)
        elif tag=="option" and self.select is not None:
            self.option={"value":a.get("value"),"text":""}; self.select["options"].append(self.option)
    def handle_data(self,data):
        if self.option is not None: self.option["text"]+=data.strip()
    def handle_endtag(self,tag):
        if tag=="option": self.option=None
        if tag=="select": self.select=None

req=Request(URL,headers={"User-Agent":"EarthquakeYohouLab/1.0"})
with urlopen(req,timeout=30) as r: html=r.read().decode("utf-8","replace")
p=Parser(); p.feed(html)
station=next(s for s in p.selects if s["name"]=="observation_cd")
years=next(s for s in p.selects if s["name"]=="YEAR")
print("STATION_COUNT",len(station["options"]))
print("HOKKAIDO_STATIONS",[x for x in station["options"] if any(k in x["text"] for k in ("札幌","千歳","苫小牧","室蘭","旭川","函館"))][:30])
print("AVAILABLE_YEARS",[x["text"] for x in years["options"]])
# One station and one year only: verify the public download endpoint without bulk retrieval.
payload=urlencode({"sol":"F5.1","observation_cd":"020862","YEAR":"2026"}).encode()
post=Request(urljoin(URL,"pos_download.php"),data=payload,headers={"User-Agent":"EarthquakeYohouLab/1.0","Referer":URL,"Content-Type":"application/x-www-form-urlencoded"})
with urlopen(post,timeout=60) as r:
    sample=r.read(4096)
    print("POST_STATUS",r.status)
    print("POST_CONTENT_TYPE",r.headers.get("Content-Type"))
    print("POST_CONTENT_DISPOSITION",r.headers.get("Content-Disposition"))
    print("POST_SAMPLE_BYTES",len(sample))
    print("POST_SAMPLE_HEAD",repr(sample[:500]))
