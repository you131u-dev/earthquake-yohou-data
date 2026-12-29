#!/usr/bin/env python3
from html.parser import HTMLParser
from urllib.request import Request, urlopen

class Probe(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_select=None; self.forms=[]; self.selects=[]; self.inputs=[]; self.buttons=[]; self.scripts=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="form": self.forms.append({k:a.get(k) for k in ("action","method","id")})
        elif tag=="select":
            self.in_select={"name":a.get("name"),"id":a.get("id"),"options":[]}; self.selects.append(self.in_select)
        elif tag=="option" and self.in_select is not None:
            self.in_select["options"].append(a.get("value"))
        elif tag=="input": self.inputs.append({k:a.get(k) for k in ("type","name","value","id")})
        elif tag=="button": self.buttons.append({k:a.get(k) for k in ("type","name","value","id")})
        elif tag=="script" and a.get("src"): self.scripts.append(a["src"])
    def handle_endtag(self,tag):
        if tag=="select": self.in_select=None

for url in ("https://terras.gsi.go.jp/pos_main.php","https://mekira.gsi.go.jp/index.html"):
    req=Request(url,headers={"User-Agent":"EarthquakeYohouLab/1.0"})
    with urlopen(req,timeout=30) as r:
        raw=r.read(); print("\nURL",r.url,"HTTP",r.status,"bytes",len(raw))
    p=Probe(); p.feed(raw.decode("utf-8","replace"))
    print("FORMS",p.forms)
    print("INPUTS",p.inputs[:80])
    print("BUTTONS",p.buttons[:50])
    for x in p.selects:
        vals=x["options"]
        print("SELECT",x["name"],"count",len(vals),"first",vals[:10],"last",vals[-5:])
    print("SCRIPTS",p.scripts)
