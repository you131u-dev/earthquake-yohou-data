#!/usr/bin/env python3
"""Investigation-only 25-baseline validation of one F5.1 offset correction.

The GSI station-code page encodes each station's 3rd-level mesh code in its
basic control-point code. Mesh-cell centers are used only to rank nearby
reference stations; they are not claimed as survey-grade station coordinates.
No production files or datasets are changed.
"""
from datetime import date, timedelta
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from statistics import median
from urllib.parse import urlencode, urljoin
from urllib.request import Request, build_opener, HTTPCookieProcessor
import csv, io, math, re

BASE = "https://terras.gsi.go.jp/"
MAIN = urljoin(BASE, "pos_main.php")
STATION_LIST = urljoin(BASE, "observation_code.php")
OFFSET_URL = "https://mekira.gsi.go.jp/JAPANESE/corrf5_1o.dat"
TARGET = "020862"
EVENT = date(2022, 10, 19)
WINDOW = 10
EXCLUDE = 1
REFERENCE_COUNT = 25
SEARCH_LIMIT = 45

opener = build_opener(HTTPCookieProcessor(CookieJar()))

class TableParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.rows=[]; self.row=None; self.cell=None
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
    # Japanese 3rd-level mesh: 8 digits (1st, 2nd and 3rd mesh).
    s=f"{mesh:08d}"
    p=int(s[0:2]); q=int(s[2:4]); r=int(s[4]); t=int(s[5]); u=int(s[6]); v=int(s[7])
    lat=p*(2/3) + r*(5/60) + u*(0.5/60)
    lon=100+q + t*(7.5/60) + v*(0.75/60)
    # center of the 3rd mesh cell
    return lat + (0.5/60/10)/2, lon + (0.75/60/10)/2

def distance_km(a,b):
    lat1,lon1=map(math.radians,a); lat2,lon2=map(math.radians,b)
    dlat=lat2-lat1; dlon=lon2-lon1
    h=math.sin(dlat/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    return 6371*2*math.asin(math.sqrt(h))

def stations():
    _,_,raw=get(STATION_LIST)
    p=TableParser(); p.feed(raw.decode("utf-8","replace"))
    out={}
    for row in p.rows:
        if len(row)<3: continue
        sid=row[0].strip()
        m=re.fullmatch(r"EL0(\d{8})\d{2}",row[1].strip())
        if not re.fullmatch(r"\d{5,6}",sid) or not m: continue
        out[sid]={"name":row[2],"mesh":int(m.group(1))}
    if TARGET not in out: raise RuntimeError(f"Target {TARGET} absent from station list")
    return out

def offsets():
    _,_,raw=get(OFFSET_URL)
    out={}
    for row in csv.reader(io.StringIO(raw.decode("cp932"))):
        if len(row)!=9 or row[0].lstrip().startswith("#"): continue
        sid=row[0].strip(); day=None if row[1]=="0001/01/01" else date.fromisoformat(row[1].replace("/","-"))
        out.setdefault(sid,[]).append({"day":day,"xyz":tuple(float(x) for x in row[2:5]),"comment":row[8].strip()})
    return out

def series_for(sid):
    payload=urlencode({"sol":"F5.1","observation_cd":sid,"YEAR":str(EVENT.year)}).encode()
    _,_,page=get(urljoin(BASE,"pos_download.php"),payload)
    p=LinkParser(); p.feed(page.decode("utf-8","replace"))
    links=[x for x in p.links if "file_download" in x]
    if not links: raise RuntimeError("no POS link")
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
            if d.year==EVENT.year: values[d]=tuple(float(x) for x in z[4:7])
        except (ValueError,IndexError): pass
    if not values: raise RuntimeError("no daily rows")
    return values

def med_xyz(values, days):
    result=[]
    for axis in range(3):
        x=[values[d][axis] for d in days if d in values]
        if len(x)<8: raise RuntimeError(f"insufficient samples {len(x)}; expected at least 8")
        result.append(median(x))
    return tuple(result)

def sub(a,b): return tuple(x-y for x,y in zip(a,b))

def main():
    st=stations(); off=offsets()
    target_pos=mesh_center(st[TARGET]["mesh"])
    before=[EVENT-timedelta(days=i) for i in range(WINDOW+EXCLUDE,EXCLUDE,-1)]
    after=[EVENT+timedelta(days=i) for i in range(EXCLUDE+1,WINDOW+EXCLUDE+1)]
    target=series_for(TARGET)
    raw_step=sub(med_xyz(target,after),med_xyz(target,before))
    target_offset=next((x for x in off.get(TARGET,[]) if x["day"]==EVENT),None)
    if not target_offset: raise RuntimeError("target event correction row missing")
    candidates=[]
    for sid,item in st.items():
        if sid==TARGET: continue
        pos=mesh_center(item["mesh"])
        candidates.append((distance_km(target_pos,pos),sid,item))
    candidates.sort(key=lambda x:x[0])
    accepted=[]; rejected=[]
    for km,sid,item in candidates[:SEARCH_LIMIT]:
        # Avoid reference stations with an offset event close to either window.
        nearby=[x for x in off.get(sid,[]) if x["day"] and abs((x["day"]-EVENT).days)<=WINDOW+EXCLUDE]
        if nearby:
            rejected.append((sid,"offset_near_event")); continue
        try:
            ref=series_for(sid)
            # Both windows must have all daily samples; this is stricter than
            # the minimum 8 used in the target diagnostic.
            if any(d not in ref for d in before+after):
                rejected.append((sid,"missing_window_days")); continue
            baseline_step=sub(sub(med_xyz(target,after),med_xyz(ref,after)),
                              sub(med_xyz(target,before),med_xyz(ref,before)))
            accepted.append({"id":sid,"name":item["name"],"distance_km":km,"step":baseline_step})
            print("REFERENCE_OK",sid,item["name"],"distance_km",round(km,2),
                  "baseline_step_mm",tuple(round(x*1000,3) for x in baseline_step))
            if len(accepted)>=REFERENCE_COUNT: break
        except Exception as e:
            rejected.append((sid,str(e)))
    if len(accepted)<REFERENCE_COUNT:
        raise RuntimeError(f"Only {len(accepted)} usable references; need {REFERENCE_COUNT}; rejected={rejected}")
    means=[]
    for axis in range(3):
        vals=sorted(x["step"][axis] for x in accepted)
        trimmed=vals[1:-1]  # discard one high and one low per component
        means.append(sum(trimmed)/len(trimmed))
    estimate=tuple(means)
    correction=target_offset["xyz"]
    residual=tuple(estimate[i]+correction[i] for i in range(3))
    norm=lambda v: math.sqrt(sum(x*x for x in v))*1000
    print("MULTIBASELINE_SUMMARY", "target",TARGET,"event",EVENT.isoformat(),
          "reference_count",len(accepted),"window_days_each_side",WINDOW,
          "excluded_event_days",EXCLUDE,"target_raw_step_mm",tuple(round(x*1000,3) for x in raw_step),
          "estimated_target_step_from_25_baselines_mm",tuple(round(x*1000,3) for x in estimate),
          "official_listed_correction_mm",tuple(round(x*1000,3) for x in correction),
          "corrected_residual_mm",tuple(round(x*1000,3) for x in residual),
          "estimate_norm_mm",round(norm(estimate),3),"residual_norm_mm",round(norm(residual),3),
          "accepted_reference_ids",[x["id"] for x in accepted],
          "mesh_center_target",target_pos,
          "NOTE","Mesh centers rank stations only; not exact surveyed coordinates.")
if __name__=="__main__": main()
