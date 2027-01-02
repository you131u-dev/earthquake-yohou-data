#!/usr/bin/env python3
"""Find nearby alternative target stations for regions lacking eligible events.

Investigation-only. Candidate proximity uses approximate mesh-cell centers.
This probes target-event availability only; it does not calculate corrections.
"""
from datetime import date, timedelta
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib.parse import urlencode, urljoin
from urllib.request import Request, build_opener, HTTPCookieProcessor
import csv, io, json, math, re
from geonet_offset_estimator import select_event_windows

BASE="https://terras.gsi.go.jp/"
MAIN=urljoin(BASE,"pos_main.php")
STATION_LIST=urljoin(BASE,"observation_code.php")
OFFSET_URL="https://mekira.gsi.go.jp/JAPANESE/corrf5_1o.dat"
WINDOW, EXCLUDE = 10, 1
MIN_EVENT, MAX_EVENT = date(2018,1,1), date(2024,12,31)
# Representative centers for the four regions with no eligible event in the first pass.
TARGETS=[("関東","171222"),("中国","021030"),("九州","021062"),("沖縄","021096")]
opener=build_opener(HTTPCookieProcessor(CookieJar()))

class LinkParser(HTMLParser):
    def __init__(self): super().__init__(); self.links=[]
    def handle_starttag(self,t,a):
        if t=="a":
            href=dict(a).get("href")
            if href: self.links.append(href)

class TableParser(HTMLParser):
    def __init__(self): super().__init__(); self.rows=[]; self.row=None; self.cell=None
    def handle_starttag(self,t,a):
        if t=="tr": self.row=[]
        elif t in ("td","th") and self.row is not None: self.cell=""
    def handle_data(self,d):
        if self.cell is not None: self.cell+=d
    def handle_endtag(self,t):
        if t in ("td","th") and self.row is not None and self.cell is not None:
            self.row.append(" ".join(self.cell.split())); self.cell=None
        elif t=="tr" and self.row is not None:
            if self.row: self.rows.append(self.row)
            self.row=None

def get(url,data=None):
    req=Request(url,data=data,headers={"User-Agent":"EarthquakeYohouLab-investigation/1.0","Referer":MAIN,"Content-Type":"application/x-www-form-urlencoded"})
    with opener.open(req,timeout=60) as r: return r.read()

def mesh_center(mesh):
    s=f"{mesh:08d}"
    p,q,r,t,u,v=int(s[:2]),int(s[2:4]),int(s[4]),int(s[5]),int(s[6]),int(s[7])
    lat=p*(2/3)+r*(5/60)+u*(0.5/60)
    lon=100+q+t*(7.5/60)+v*(0.75/60)
    return lat+(0.5/60)/2,lon+(0.75/60)/2

def distance_km(a,b):
    a1,o1=map(math.radians,a); a2,o2=map(math.radians,b)
    h=math.sin((a2-a1)/2)**2+math.cos(a1)*math.cos(a2)*math.sin((o2-o1)/2)**2
    return 6371*2*math.asin(math.sqrt(h))

MAX_EVENTS_PER_STATION = 3
MAX_CANDIDATES_PER_REGION = 15

def find_eligible_events(events, available_days, max_events=MAX_EVENTS_PER_STATION):
    available = {day: True for day in available_days}
    all_events = set(events)
    eligible = []
    for event in sorted(all_events, reverse=True):
        before, after = select_event_windows(
            available, event, window=WINDOW, max_days=50, exclude_days=EXCLUDE
        )
        if before is None or after is None:
            continue
        if all_events.intersection(before + after):
            continue
        eligible.append(event)
        if len(eligible) >= max_events:
            break
    return eligible

def main():
    p=TableParser(); p.feed(get(STATION_LIST).decode("utf-8","replace"))
    stations={}
    for row in p.rows:
        if len(row)<3: continue
        m=re.fullmatch(r"EL0(\d{8})\d{2}",row[1].strip())
        if re.fullmatch(r"\d{5,6}",row[0].strip()) and m:
            stations[row[0].strip()]={"name":row[2],"mesh":int(m.group(1))}
    offsets={}
    for row in csv.reader(io.StringIO(get(OFFSET_URL).decode("cp932"))):
        if len(row)!=9 or row[0].lstrip().startswith("#"): continue
        sid=row[0].strip()
        if row[1]=="0001/01/01": continue
        try: d=date.fromisoformat(row[1].replace("/","-"))
        except ValueError: continue
        if MIN_EVENT<=d<=MAX_EVENT: offsets.setdefault(sid,[]).append(d)
    print("ALTERNATIVE_PROBE_CATALOG",len(stations),"stations_with_events",len(offsets))
    candidate_output = {}
    for region,base_id in TARGETS:
        if base_id not in stations:
            print("ALTERNATIVE_REGION_SKIP",region,"base_station_missing"); continue
        origin=mesh_center(stations[base_id]["mesh"])
        ranked=[]
        for sid,item in stations.items():
            if sid==base_id or sid not in offsets: continue
            km=distance_km(origin,mesh_center(item["mesh"]))
            if km<=100: ranked.append((km,sid,item))
        ranked.sort(key=lambda x:x[0])
        eligible=[]
        for km,sid,item in ranked[:15]:
            years=sorted({d.year for d in offsets[sid] if MIN_EVENT <= d <= MAX_EVENT},reverse=True)
            found_events=[]
            for year in years:
                try:
                    payload=urlencode({"sol":"F5.1","observation_cd":sid,"YEAR":str(year)}).encode()
                    page=get(urljoin(BASE,"pos_download.php"),payload)
                    q=LinkParser(); q.feed(page.decode("utf-8","replace"))
                    links=[x for x in q.links if "file_download" in x]
                    if not links: continue
                    txt=get(urljoin(MAIN,links[0])).decode("utf-8","replace")
                    data=False; days=set()
                    for line in txt.splitlines():
                        if line.strip()=="+DATA": data=True; continue
                        if line.strip()=="-DATA": data=False; continue
                        if not data or not line.strip() or line.lstrip().startswith("*"): continue
                        z=line.split()
                        if len(z)<7: continue
                        try:
                            d=date(int(z[0]),int(z[1]),int(z[2]))
                            if d.year==year: days.add(d)
                        except ValueError: pass
                    events_in_year=[d for d in offsets[sid] if d.year==year]
                    found_events.extend(find_eligible_events(
                        events_in_year, days,
                        max_events=MAX_EVENTS_PER_STATION-len(found_events)
                    ))
                    if len(found_events)>=MAX_EVENTS_PER_STATION: break
                except Exception:
                    continue
            for found in found_events:
                eligible.append((km,sid,item["name"],found.isoformat()))
                print("ALTERNATIVE_ELIGIBLE",region,"station",sid,item["name"],
                      "distance_km",round(km,2),"event",found.isoformat())
                if len(eligible)>=MAX_CANDIDATES_PER_REGION: break
            if len(eligible)>=MAX_CANDIDATES_PER_REGION: break
        print("ALTERNATIVE_REGION_SUMMARY",region,"candidates_checked",min(len(ranked),15),"eligible_event_candidates",len(eligible))
        candidate_output[region] = [
            {"station_id": sid, "name": name, "distance_km": round(km, 2), "event": event}
            for km, sid, name, event in eligible
        ]
        if not eligible: print("ALTERNATIVE_NONE",region)
    with open("geonet_alternative_candidates.json", "w", encoding="utf-8") as output:
        json.dump(candidate_output, output, ensure_ascii=False, indent=2)
    print("ALTERNATIVE_CANDIDATE_FILE", "geonet_alternative_candidates.json",
          "regions_with_candidates", sum(bool(items) for items in candidate_output.values()))
if __name__=="__main__": main()
