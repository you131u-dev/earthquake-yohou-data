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
print("YEARS",[x["text"] for x in years["options"]])
# A single-station, single-year test only.
payload=urlencode({"sol":"F5.1","observation_cd":"020862","YEAR":"2026"}).encode()
status,h,body=get(urljoin(BASE,"pos_download.php"),payload)
page=Parser(); page.feed(body.decode("utf-8","replace"))
links=[x for x in page.links if x and "file_download" in x]
print("RESULT_PAGE_STATUS",status,"BYTES",len(body),"DOWNLOAD_LINKS",links)
if not links: raise SystemExit("No coordinate download link found")
status,h,data=get(urljoin(URL,links[0]))
print("FILE_STATUS",status)
print("FILE_CONTENT_TYPE",h.get("Content-Type"))
print("FILE_DISPOSITION",h.get("Content-Disposition"))
print("FILE_BYTES",len(data))
print("FILE_HEAD",repr(data[:600]))
if len(data)<100 or b"<!doctype html" in data[:100].lower():
 raise SystemExit("Download did not return a coordinate data file")
