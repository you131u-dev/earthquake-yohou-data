#!/usr/bin/env python3
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.parse import urlencode, urljoin

URL="https://terras.gsi.go.jp/pos_main.php"
class Parser(HTMLParser):
 def __init__(self): super().__init__(); self.select=None; self.option=None; self.selects=[]; self.links=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=="select": self.select={"name":a.get("name"),"options":[]}; self.selects.append(self.select)
  elif tag=="option" and self.select is not None: self.option={"value":a.get("value"),"text":""}; self.select["options"].append(self.option)
  elif tag=="a": self.links.append(a.get("href"))
 def handle_data(self,data):
  if self.option is not None: self.option["text"]+=data.strip()
 def handle_endtag(self,tag):
  if tag=="option": self.option=None
  if tag=="select": self.select=None

def get(url,data=None):
 req=Request(url,data=data,headers={"User-Agent":"EarthquakeYohouLab/1.0","Referer":URL,"Content-Type":"application/x-www-form-urlencoded"})
 with urlopen(req,timeout=60) as r: return r.status,r.headers, r.read()
with urlopen(Request(URL,headers={"User-Agent":"EarthquakeYohouLab/1.0"}),timeout=30) as r: html=r.read().decode("utf-8","replace")
p=Parser(); p.feed(html)
station=next(s for s in p.selects if s["name"]=="observation_cd")
years=next(s for s in p.selects if s["name"]=="YEAR")
print("STATION_COUNT",len(station["options"]))
print("AVAILABLE_YEARS",[x["text"] for x in years["options"]])
# Inspect response page for one station/year; no bulk request.
payload=urlencode({"sol":"F5.1","observation_cd":"020862","YEAR":"2026"}).encode()
status,headers,body=get(urljoin(URL,"pos_download.php"),payload)
out=body.decode("utf-8","replace")
print("POST_STATUS",status,"TYPE",headers.get("Content-Type"),"BYTES",len(body))
print("POST_BODY",out[:6000])
q=Parser(); q.feed(out); print("RESPONSE_LINKS",q.links)
