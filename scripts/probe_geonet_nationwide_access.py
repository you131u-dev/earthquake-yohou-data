#!/usr/bin/env python3
"""Investigation-only probe of geographically distributed GSI GEONET stations."""
from datetime import date
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib.parse import urlencode, urljoin
from urllib.request import Request, build_opener, HTTPCookieProcessor
import csv, io

BASE="https://terras.gsi.go.jp/"
MAIN=urljoin(BASE,"pos_main.php")
OFFSET="https://mekira.gsi.go.jp/JAPANESE/corrf5_1o.dat"
YEARS=(2025,2026)
REGIONS={
 "北海道":("札幌","旭川","函館"),"東北":("仙台","盛岡","青森"),
 "関東":("東京","水戸","宇都宮"),"中部":("名古屋","新潟","金沢"),
 "近畿":("大阪","京都","神戸"),"中国":("広島","岡山","山口"),
 "四国":("高松","松山","高知"),"九州":("福岡","熊本","鹿児島"),
 "沖縄":("那覇","石垣")}
class Parser(HTMLParser):
 def __init__(self): super().__init__(); self.sel=None; self.opt=None; self.selects=[]; self.links=[]
 def handle_starttag(self,t,a):
  a=dict(a)
  if t=="select": self.sel={"name":a.get("name"),"options":[]}; self.selects.append(self.sel)
  elif t=="option" and self.sel is not None: self.opt={"value":a.get("value"),"text":""}; self.sel["options"].append(self.opt)
  elif t=="a": self.links.append(a.get("href"))
 def handle_data(self,d):
  if self.opt is not None: self.opt["text"]+=d.strip()
 def handle_endtag(self,t):
  if t=="option": self.opt=None
  elif t=="select": self.sel=None
opener=build_opener(HTTPCookieProcessor(CookieJar()))
def get(url,data=None):
 req=Request(url,data=data,headers={"User-Agent":"EarthquakeYohouLab-investigation/1.0","Referer":MAIN,"Content-Type":"application/x-www-form-urlencoded"})
 with opener.open(req,timeout=60) as r: return r.status,r.headers,r.read()
def main():
 status,_,page=get(MAIN)
 if status!=200: raise RuntimeError(f"GSI form HTTP {status}")
 p=Parser(); p.feed(page.decode("utf-8","replace"))
 s=next((x for x in p.selects if x["name"]=="observation_cd"),None)
 if not s: raise RuntimeError("No station selector")
 opts=s["options"]; print("GSI_STATION_SELECTOR_COUNT",len(opts))
 selected={}
 for region,keys in REGIONS.items():
  found=next(((o["value"],o["text"]) for key in keys for o in opts if key in o["text"] and o["value"]),None)
  if found: selected[region]=found
 print("REGION_STATIONS_SELECTED",selected)
 for o in opts:
  if any(k in o["text"] for keys in REGIONS.values() for k in keys): print("STATION_OPTION",o["value"],o["text"])
 if len(selected)<5: raise RuntimeError(f"Too few regional station matches: {selected}")
 _,_,raw_offsets=get(OFFSET)
 rows=csv.reader(io.StringIO(raw_offsets.decode("cp932")))
 counts={}
 for row in rows:
  if len(row)==9 and not row[0].lstrip().startswith("#"): counts[row[0].strip()]=counts.get(row[0].strip(),0)+1
 print("OFFSET_FILE_STATION_COUNT",len(counts))
 successes=0; failures=[]
 for region,(station,label) in selected.items():
  for year in YEARS:
   try:
    form=urlencode({"sol":"F5.1","observation_cd":station,"YEAR":str(year)}).encode()
    _,_,body=get(urljoin(BASE,"pos_download.php"),form)
    rp=Parser(); rp.feed(body.decode("utf-8","replace"))
    links=[x for x in rp.links if x and "file_download" in x]
    if not links: raise RuntimeError("No download link from GSI")
    status,headers,data=get(urljoin(MAIN,links[0]))
    if status!=200: raise RuntimeError(f"HTTP {status}")
    txt=data.decode("utf-8","replace")
    if f"ID           {station}" not in txt[:1200]: raise RuntimeError("Station ID mismatch")
    frame=[x.strip() for x in txt.splitlines() if "ITRF" in x.upper() or "COORDINATE" in x.upper()]
    in_data=False; days=[]
    for line in txt.splitlines():
     if line.strip()=="+DATA": in_data=True; continue
     if line.strip()=="-DATA": in_data=False; continue
     if not in_data or not line.strip() or line.lstrip().startswith("*"): continue
     parts=line.split()
     if len(parts)<7: continue
     try: days.append(date(int(parts[0]),int(parts[1]),int(parts[2]))); tuple(float(v) for v in parts[4:7])
     except (ValueError,IndexError): continue
    if not days: raise RuntimeError("No daily coordinate rows")
    if any(d.year!=year for d in days): raise RuntimeError("Unexpected data year")
    print("NATIONWIDE_SAMPLE_OK",region,station,label,year,"rows",len(days),"first",min(days).isoformat(),"last",max(days).isoformat(),"frame_metadata",frame,"offset_records",counts.get(station,0),"bytes",len(data),"filename",headers.get("Content-Disposition"))
    successes+=1
   except Exception as e:
    failures.append((region,station,year,str(e))); print("NATIONWIDE_SAMPLE_FAIL",region,station,label,year,repr(e))
 print("NATIONWIDE_SAMPLE_SUMMARY",successes,"of",len(selected)*len(YEARS),"successful")
 if failures: raise SystemExit(f"Regional probe failures: {failures}")
if __name__=="__main__": main()
