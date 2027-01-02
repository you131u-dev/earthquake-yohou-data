#!/usr/bin/env python3
"""Investigation-only regional GEONET multi-baseline correction checks.

Runs one eligible historical correction event for representative stations in
nine Japanese regions. Mesh-cell centers rank candidates only; they are not
survey-grade station coordinates. No production data is changed.
"""
from datetime import date, timedelta
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib.parse import urlencode, urljoin
from urllib.request import Request, build_opener, HTTPCookieProcessor
import csv, io, math, re, time
from geonet_offset_estimator import mean_xyz, select_event_windows, estimate_xyz_from_25_baselines

BASE = "https://terras.gsi.go.jp/"
MAIN = urljoin(BASE, "pos_main.php")
STATION_LIST = urljoin(BASE, "observation_code.php")
OFFSET_URL = "https://mekira.gsi.go.jp/JAPANESE/corrf5_1o.dat"
TARGETS = [
    ("北海道", "020882"), ("東北", "091179"), ("関東", "171222"),
    ("中部", "960630"), ("近畿", "181227"), ("中国", "021030"),
    ("四国", "141204"), ("九州", "021062"), ("沖縄", "021096"),
]
WINDOW, EXCLUDE, REFERENCE_COUNT, SEARCH_LIMIT = 10, 1, 25, 45
MIN_EVENT, MAX_EVENT = date(2018,1,1), date(2024,12,31)
opener = build_opener(HTTPCookieProcessor(CookieJar()))

class TableParser(HTMLParser):
    def __init__(self): super().__init__(); self.rows=[]; self.row=None; self.cell=None
    def handle_starttag(self, tag, attrs):
        if tag == "tr": self.row=[]
        elif tag in ("td","th") and self.row is not None: self.cell=""
    def handle_data(self, data):
        if self.cell is not None: self.cell += data
    def handle_endtag(self, tag):
        if tag in ("td","th") and self.row is not None and self.cell is not None:
            self.row.append(" ".join(self.cell.split())); self.cell=None
        elif tag=="tr" and self.row is not None:
            if self.row: self.rows.append(self.row)
            self.row=None

class LinkParser(HTMLParser):
    def __init__(self): super().__init__(); self.links=[]
    def handle_starttag(self, tag, attrs):
        if tag=="a":
            href=dict(attrs).get("href")
            if href: self.links.append(href)

def get(url, data=None):
    req=Request(url,data=data,headers={"User-Agent":"EarthquakeYohouLab-investigation/1.0",
        "Referer":MAIN,"Content-Type":"application/x-www-form-urlencoded"})
    with opener.open(req,timeout=60) as r: return r.status,r.headers,r.read()

def mesh_center(mesh):
    s=f"{mesh:08d}"
    p,q,r,t,u,v=int(s[:2]),int(s[2:4]),int(s[4]),int(s[5]),int(s[6]),int(s[7])
    lat=p*(2/3)+r*(5/60)+u*(0.5/60)
    lon=100+q+t*(7.5/60)+v*(0.75/60)
    return lat+(0.5/60)/2, lon+(0.75/60)/2

def distance_km(a,b):
    a1,o1=map(math.radians,a); a2,o2=map(math.radians,b)
    h=math.sin((a2-a1)/2)**2+math.cos(a1)*math.cos(a2)*math.sin((o2-o1)/2)**2
    return 6371*2*math.asin(math.sqrt(h))

def load_stations():
    _,_,raw=get(STATION_LIST); p=TableParser(); p.feed(raw.decode("utf-8","replace"))
    out={}
    for row in p.rows:
        if len(row)<3: continue
        m=re.fullmatch(r"EL0(\d{8})\d{2}",row[1].strip())
        if re.fullmatch(r"\d{5,6}",row[0].strip()) and m:
            out[row[0].strip()]={"name":row[2],"mesh":int(m.group(1))}
    return out

def load_offsets():
    _,_,raw=get(OFFSET_URL); out={}
    for row in csv.reader(io.StringIO(raw.decode("cp932"))):
        if len(row)!=9 or row[0].lstrip().startswith("#"): continue
        sid=row[0].strip()
        day=None if row[1]=="0001/01/01" else date.fromisoformat(row[1].replace("/","-"))
        out.setdefault(sid,[]).append({"day":day,"xyz":tuple(float(x) for x in row[2:5])})
    return out

def load_series(sid, year):
    payload=urlencode({"sol":"F5.1","observation_cd":sid,"YEAR":str(year)}).encode()
    _,_,page=get(urljoin(BASE,"pos_download.php"),payload)
    p=LinkParser(); p.feed(page.decode("utf-8","replace"))
    links=[x for x in p.links if "file_download" in x]
    if not links: raise RuntimeError("no POS download link")
    _,_,raw=get(urljoin(MAIN,links[0]))
    txt=raw.decode("utf-8","replace")
    if sid not in txt[:1200]: raise RuntimeError("station ID mismatch")
    data=False; values={}
    for line in txt.splitlines():
        if line.strip()=="+DATA": data=True; continue
        if line.strip()=="-DATA": data=False; continue
        if not data or not line.strip() or line.lstrip().startswith("*"): continue
        z=line.split()
        if len(z)<7: continue
        try:
            d=date(int(z[0]),int(z[1]),int(z[2]))
            if d.year==year: values[d]=tuple(float(x) for x in z[4:7])
        except (ValueError,IndexError): pass
    if not values: raise RuntimeError("no daily POS rows")
    return values

def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def norm(v): return math.sqrt(sum(x*x for x in v))*1000

def filter_candidates_by_radius(candidates, max_radius_km=None):
    """Keep only approximate mesh-centre candidates within the investigation radius."""
    if max_radius_km is None:
        return candidates
    return [candidate for candidate in candidates if candidate[0] <= max_radius_km]

def correction_reduces_residual(estimate, correction):
    """Whether applying the listed correction reduces the estimated step norm."""
    residual = tuple(estimate[i] + correction[i] for i in range(3))
    return norm(residual) < norm(estimate)

def event_windows(event, values):
    return select_event_windows(
        values, event, window=WINDOW, max_days=50, exclude_days=EXCLUDE
    )

def choose_event(rows, target_series, required_event=None):
    candidates=sorted((r for r in rows if r["day"] and MIN_EVENT<=r["day"]<=MAX_EVENT
                       and (required_event is None or r["day"] == required_event)),
                      key=lambda r:r["day"], reverse=True)
    for row in candidates:
        before,after=event_windows(row["day"],target_series)
        if before is None or after is None:
            continue
        other_events = {
            item["day"] for item in rows
            if item["day"] and item["day"] != row["day"]
        }
        if other_events.intersection(before + after):
            continue
        return row,before,after
    return None,None,None

def validate_region(region, target_id, stations, offsets, required_event=None,
                    max_reference_radius_km=None, max_reference_candidates=SEARCH_LIMIT):
    if target_id not in stations:
        print("REGION_SKIP",region,target_id,"target_missing_station_catalog"); return None
    target_pos=mesh_center(stations[target_id]["mesh"])
    # Try the latest eligible offset event for which the target has complete windows.
    target_series_by_year={}
    target_series=None; event_row=before=after=None
    target_years = ([required_event.year] if required_event else
        sorted({r["day"].year for r in offsets.get(target_id,[]) if r["day"] and MIN_EVENT<=r["day"]<=MAX_EVENT}, reverse=True))
    for year in target_years:
        try:
            target_series=load_series(target_id,year); target_series_by_year[year]=target_series
            event_row,before,after=choose_event(offsets.get(target_id,[]),target_series,required_event)
            if event_row: break
        except Exception as e:
            print("TARGET_YEAR_SKIP",region,target_id,year,str(e))
    if not event_row:
        reason = "required_event_not_eligible" if required_event else "no_eligible_target_offset_with_complete_windows"
        print("REGION_SKIP",region,target_id,reason, required_event.isoformat() if required_event else "")
        return None
    event=event_row["day"]; year=event.year
    print("REGION_EVENT",region,target_id,stations[target_id]["name"],event.isoformat())
    candidates=[]
    for sid,item in stations.items():
        if sid==target_id: continue
        candidates.append((distance_km(target_pos,mesh_center(item["mesh"])),sid,item))
    candidates.sort(key=lambda x:x[0])
    candidates = filter_candidates_by_radius(candidates, max_reference_radius_km)
    accepted=[]; rejected=[]
    for km,sid,item in candidates[:max_reference_candidates]:
        near=[r for r in offsets.get(sid,[]) if r["day"] in before+after]
        if near:
            rejected.append((sid,"offset_near_event")); continue
        try:
            ref=load_series(sid,year)
            if any(d not in ref for d in before+after):
                rejected.append((sid,"missing_window_days")); continue
            delta=sub(sub(mean_xyz(target_series,after),mean_xyz(ref,after)),
                      sub(mean_xyz(target_series,before),mean_xyz(ref,before)))
            accepted.append((sid,km,delta))
            if len(accepted)>=REFERENCE_COUNT: break
        except Exception as e: rejected.append((sid,str(e)))
    if len(accepted)<REFERENCE_COUNT:
        print("REGION_INSUFFICIENT",region,event.isoformat(),"usable",len(accepted),"needed",REFERENCE_COUNT,
              "max_reference_radius_km",max_reference_radius_km,
              "rejected_sample",rejected[:8]); return None
    estimate=estimate_xyz_from_25_baselines([x[2] for x in accepted])
    correction=event_row["xyz"]
    residual=tuple(estimate[i]+correction[i] for i in range(3))
    print("REGION_RESULT",region,"target",target_id,"event",event.isoformat(),
          "reference_count",len(accepted),"nearest_km",round(accepted[0][1],2),
          "farthest_km",round(accepted[-1][1],2),
          "estimated_step_mm",tuple(round(x*1000,3) for x in estimate),
          "listed_correction_mm",tuple(round(x*1000,3) for x in correction),
          "residual_mm",tuple(round(x*1000,3) for x in residual),
          "estimate_norm_mm",round(norm(estimate),3),"residual_norm_mm",round(norm(residual),3),
          "residual_smaller",norm(residual)<norm(estimate))
    estimate_norm = norm(estimate)
    residual_norm = norm(residual)
    correction_improves = correction_reduces_residual(estimate, correction)
    print("REGION_CORRECTION_EFFECT", region,
          "reduces_estimated_step_norm", correction_improves,
          "estimate_norm_mm", round(estimate_norm, 3),
          "residual_norm_mm", round(residual_norm, 3))
    return {
        "baseline_coverage": True,
        "correction_reduces_residual": correction_improves,
        "estimate_norm_mm": estimate_norm,
        "residual_norm_mm": residual_norm,
        "reference_count": len(accepted),
        "farthest_reference_km": accepted[-1][1],
        "reference_stations": [
            {"station_id": sid, "distance_km": round(km, 2)}
            for sid, km, _ in accepted
        ],
    }

def main():
    stations=load_stations(); offsets=load_offsets()
    print("STATION_CATALOG_COUNT",len(stations),"OFFSET_STATION_COUNT",len(offsets))
    coverage_regions=0
    improved_regions=0
    for region,target in TARGETS:
        try:
            result=validate_region(region,target,stations,offsets)
            if result:
                coverage_regions+=1
                if result["correction_reduces_residual"]:
                    improved_regions+=1
        except Exception as e:
            print("REGION_ERROR",region,target,repr(e))
        time.sleep(0.2)
    print("REGIONAL_BASELINE_COVERAGE_SUMMARY","coverage_regions",coverage_regions,"of",len(TARGETS))
    print("REGIONAL_CORRECTION_IMPROVEMENT_SUMMARY","improved_regions",improved_regions,"of",coverage_regions)
    if coverage_regions<3: raise SystemExit("Fewer than 3 regions had sufficient 25-reference coverage; do not treat regional coverage as established.")

if __name__=="__main__": main()
