#!/usr/bin/env python3
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.parse import urlencode

URL="https://terras.gsi.go.jp/pos_main.php"
class Parser(HTMLParser):
    def __init__(self):
        super().__init__(); self.select=None; self.option=None; self.selects=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="select":
            self.select={"name":a.get("name"),"options":[]}; self.selects.append(self.select)
        elif tag=="option" and self.select is not None:
            self.option={"value":a.get("value"),"text":""}
            self.select["options"].append(self.option)
    def handle_data(self,data):
        if self.option is not None: self.option["text"]+=data.strip()
    def handle_endtag(self,tag):
        if tag=="option": self.option=None
        if tag=="select": self.select=None

req=Request(URL,headers={"User-Agent":"EarthquakeYohouLab/1.0"})
with urlopen(req,timeout=30) as r: html=r.read().decode("utf-8","replace")
p=Parser(); p.feed(html)
for s in p.selects:
    print("SELECT",s["name"],"COUNT",len(s["options"]))
    if s["name"]=="observation_cd":
        print("STATIONS_FIRST_30",s["options"][:30])
    if s["name"]=="YEAR":
        print("YEARS",s["options"])
