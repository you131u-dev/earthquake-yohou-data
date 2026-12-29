#!/usr/bin/env python3
from html.parser import HTMLParser
from urllib.request import Request, urlopen

URL = "https://terras.gsi.go.jp/pos_main.php"

class Probe(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_select = None
        self.forms = []
        self.selects = []
        self.scripts = []
        self.links = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self.forms.append({"action": a.get("action"), "method": a.get("method"), "id": a.get("id")})
        elif tag == "select":
            self.in_select = {"name": a.get("name"), "id": a.get("id"), "options": []}
            self.selects.append(self.in_select)
        elif tag == "option" and self.in_select is not None:
            self.in_select["options"].append(a.get("value"))
        elif tag == "script" and a.get("src"):
            self.scripts.append(a["src"])
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
    def handle_endtag(self, tag):
        if tag == "select":
            self.in_select = None

req = Request(URL, headers={"User-Agent": "EarthquakeYohouLab/1.0 public-data integration check"})
with urlopen(req, timeout=30) as r:
    raw = r.read()
    print("HTTP", r.status, "bytes", len(raw), "final_url", r.url)
p = Probe()
p.feed(raw.decode("utf-8", "replace"))
print("FORMS", p.forms)
print("SELECTS", p.selects)
print("SCRIPTS", p.scripts)
print("DOWNLOAD_LINKS", [x for x in p.links if ".pos" in x or "download" in x.lower() or "pos" in x.lower()][:30])
