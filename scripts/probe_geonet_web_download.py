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
 print("POS_ROWS",station,year,[x for x in data_lines[:2]])
 if len(data)<100 or "ID           "+station not in decoded[:1000]:
  raise SystemExit("Unexpected/non-coordinate file for "+station+" "+year)

# Official F5.1 offset-correction file: inspect only; do not apply until format is understood.
offset_url="https://mekira.gsi.go.jp/JAPANESE/corrf5_1o.dat"
try:
 status,h,offset=get(offset_url)
 print("OFFSET_STATUS",status)
 print("OFFSET_TYPE",h.get("Content-Type"))
 print("OFFSET_DISPOSITION",h.get("Content-Disposition"))
 print("OFFSET_BYTES",len(offset))
 print("OFFSET_HEAD",repr(offset[:1600]))
 offset_text=offset.decode("cp932","replace")
 offset_lines=offset_text.splitlines()
 print("OFFSET_TOTAL_LINES",len(offset_lines))
 print("OFFSET_FIRST_DATA",offset_lines[10:18])
 for sid in ("020862","950128","940018"):
  matches=[line for line in offset_lines if line.startswith(sid+",")]
  print("OFFSET_STATION",sid,"COUNT",len(matches),"ROWS",matches[:30])
 if len(offset)<100 or b"<html" in offset[:200].lower():
  raise SystemExit("Offset correction endpoint did not return a data file")
except Exception as e:
 print("OFFSET_ERROR",repr(e))
 raise
