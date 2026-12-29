#!/usr/bin/env python3
from html.parser import HTMLParser
from urllib.request import Request, urlopen

class Probe(HTMLParser):
    def __init__(self):
        super().__init__(); self.forms=[]; self.form=None; self.select=None; self.scripts=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="form":
            self.form={"action":a.get("action"),"method":a.get("method"),"fields":[]}; self.forms.append(self.form)
        elif tag=="input" and self.form is not None:
            self.form["fields"].append({"tag":"input","type":a.get("type"),"name":a.get("name"),"value":a.get("value")})
        elif tag=="select" and self.form is not None:
            self.select={"tag":"select","name":a.get("name"),"options":[]}; self.form["fields"].append(self.select)
        elif tag=="option" and self.select is not None:
            self.select["options"].append(a.get("value"))
        elif tag=="button" and self.form is not None:
            self.form["fields"].append({"tag":"button","type":a.get("type"),"name":a.get("name"),"id":a.get("id")})
        elif tag=="script" and a.get("src"): self.scripts.append(a["src"])
    def handle_endtag(self,tag):
        if tag=="select": self.select=None
        if tag=="form": self.form=None

def get(url):
    with urlopen(Request(url,headers={"User-Agent":"EarthquakeYohouLab/1.0"}),timeout=30) as r:
        return r.read().decode("utf-8","replace")

for url in ("https://terras.gsi.go.jp/pos_main.php","https://mekira.gsi.go.jp/index.html"):
    html=get(url); p=Probe(); p.feed(html)
    print("\nPAGE",url,"bytes",len(html))
    for form in p.forms:
        summary=[]
        for field in form["fields"]:
            if field["tag"]=="select":
                vals=field["options"]
                summary.append({"select":field["name"],"count":len(vals),"first":vals[:5]})
            else: summary.append(field)
        print("FORM",form["action"],form["method"],summary)
    print("SCRIPTS",p.scripts)
    if "mekira.gsi.go.jp" in url:
        js=get("https://mekira.gsi.go.jp/js/app.js")
        lines=js.splitlines()
        for key in ("ajax_stations","ajax_vectors","ajax_coordinate","ajax_baseline","AJAX_BASE_URL","downloadCoordinateTransformationVectors","_download ="):
            for idx,line in enumerate(lines):
                if key in line:
                    print("JS_CONTEXT",key,"\\n".join(lines[max(0,idx-2):min(len(lines),idx+12)])[:2200])
