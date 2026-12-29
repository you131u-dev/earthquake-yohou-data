#!/usr/bin/env python3
from html.parser import HTMLParser
from urllib.request import Request, build_opener, HTTPCookieProcessor
from urllib.parse import urlencode, urljoin
from http.cookiejar import CookieJar

BASE="https://terras.gsi.go.jp/"
URL=urljoin(BASE,"pos_main.php")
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

opener=build_opener(HTTPCookieProcessor(CookieJar()))
def get(url,data=None):
 req=Request(url,data=data,headers={"User-Agent":"EarthquakeYohouLab/1.0","Referer":URL,"Content-Type":"application/x-www-form-urlencoded"})
 with opener.open(req,timeout=60) as r: return r.status,r.headers,r.read()
status,h,html=get(URL)
p=Parser(); p.feed(html.decode("utf-8","replace"))
stations=next(s for s in p.selects if s["name"]=="observation_cd")
years=next(s for s in p.selects if s["name"]=="YEAR")
print("STATION_COUNT",len(stations["options"]))
print("YEAR_OPTIONS",[x["text"] for x in years["options"]])
known={x["value"] for x in stations["options"]}
tests=[("020862","2025"),("020862","2026"),("950128","2025"),("950128","2026"),("940018","2025"),("940018","2026")]
for station,year in tests:
 if station not in known:
  print("SKIP",station,year,"station not in selector"); continue
 payload=urlencode({"sol":"F5.1","observation_cd":station,"YEAR":year}).encode()
 status,h,body=get(urljoin(BASE,"pos_download.php"),payload)
 page=Parser(); page.feed(body.decode("utf-8","replace"))
 links=[x for x in page.links if x and "file_download" in x]
 if not links:
  print("NO_LINK",station,year,"status",status,"bytes",len(body)); continue
 status,h,data=get(urljoin(URL,links[0]))
 decoded=data.decode("utf-8","replace")
 data_lines=[]
 in_data=False
 for line in decoded.splitlines():
  if line.strip()==" +DATA" or line.strip()=="+DATA": in_data=True; continue
  if line.strip()=="-DATA": in_data=False
  if in_data and line.strip() and not line.lstrip().startswith("*"): data_lines.append(line)
 print("SAMPLE",station,year,"status",status,"type",h.get("Content-Type"),"bytes",len(data),"filename",h.get("Content-Disposition"),"data_rows",len(data_lines),"header",repr(decoded[:230]))
 if len(data)<100 or "ID           "+station not in decoded[:1000]:
  raise SystemExit("Unexpected/non-coordinate file for "+station+" "+year)
