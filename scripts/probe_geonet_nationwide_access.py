#!/usr/bin/env python3
"""Nationwide access probe for a small, geographically distributed GEONET sample.

Investigation only: downloads F5.1 daily coordinate files through GSI's public
web form and checks that the station/year files are genuine, non-empty POS
series. It does not estimate offsets or publish production data.
"""
from datetime import date
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib.parse import urlencode, urljoin
from urllib.request import Request, build_opener, HTTPCookieProcessor
import csv
import io

BASE = "https://terras.gsi.go.jp/"
MAIN_URL = urljoin(BASE, "pos_main.php")
OFFSET_URL = "https://mekira.gsi.go.jp/JAPANESE/corrf5_1o.dat"
YEARS = (2025, 2026)
# Distributed sample used only to verify nationwide data access.
STATIONS = {
    "020862": "Asahikawa / Hokkaido",
    "950128": "Sapporo / Hokkaido",
    "020919": "Natori / Tohoku",
    "950336": "Osaka / Kinki",
    "021062": "Fukuoka / Kyushu",
}


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.select = None
        self.option = None
        self.selects = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "select":
            self.select = {"name": attrs.get("name"), "options": []}
            self.selects.append(self.select)
        elif tag == "option" and self.select is not None:
            self.option = {"value": attrs.get("value"), "text": ""}
            self.select["options"].append(self.option)
        elif tag == "a":
            self.links.append(attrs.get("href"))

    def handle_data(self, data):
        if self.option is not None:
            self.option["text"] += data.strip()

    def handle_endtag(self, tag):
        if tag == "option":
            self.option = None
        elif tag == "select":
            self.select = None


opener = build_opener(HTTPCookieProcessor(CookieJar()))


def get(url, data=None):
    request = Request(
        url,
        data=data,
        headers={
            "User-Agent": "EarthquakeYohouLab-investigation/1.0",
            "Referer": MAIN_URL,
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    with opener.open(request, timeout=60) as response:
        return response.status, response.headers, response.read()


def parse_pos(raw, station, year):
    text = raw.decode("utf-8", "replace")
    if f"ID           {station}" not in text[:1200]:
        raise RuntimeError(f"Station ID mismatch: expected {station}")
    if "COORDINATE ITRF2020" not in text[:5000]:
        raise RuntimeError(f"Unexpected reference frame for {station} {year}")
    in_data = False
    dates = []
    for line in text.splitlines():
        if line.strip() == "+DATA":
            in_data = True
            continue
        if line.strip() == "-DATA":
            in_data = False
            continue
        if not in_data or not line.strip() or line.lstrip().startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 7:
            continue
        try:
            dates.append(date(int(parts[0]), int(parts[1]), int(parts[2])))
            tuple(float(v) for v in parts[4:7])
        except (ValueError, IndexError):
            continue
    if not dates:
        raise RuntimeError(f"No daily coordinate rows: {station} {year}")
    if any(day.year != year for day in dates):
        raise RuntimeError(f"Unexpected date year in {station} {year}")
    return dates


def offset_station_counts():
    status, _, raw = get(OFFSET_URL)
    if status != 200 or len(raw) < 1000:
        raise RuntimeError(f"Offset file unavailable: HTTP {status}, {len(raw)} bytes")
    rows = csv.reader(io.StringIO(raw.decode("cp932")))
    counts = {station: 0 for station in STATIONS}
    for row in rows:
        if len(row) != 9 or row[0].lstrip().startswith("#"):
            continue
        station = row[0].strip()
        if station in counts:
            counts[station] += 1
    return counts


def main():
    status, _, page = get(MAIN_URL)
    if status != 200:
        raise RuntimeError(f"GSI form unavailable: HTTP {status}")
    parser = PageParser()
    parser.feed(page.decode("utf-8", "replace"))
    station_select = next((s for s in parser.selects if s["name"] == "observation_cd"), None)
    if station_select is None:
        raise RuntimeError("Could not locate GSI station selector")
    available = {option["value"] for option in station_select["options"]}
    missing = sorted(set(STATIONS) - available)
    if missing:
        raise RuntimeError(f"Sample stations missing from GSI selector: {missing}")

    print("GSI_STATION_SELECTOR_COUNT", len(available))
    offsets = offset_station_counts()
    print("OFFSET_FILE_ROWS_BY_STATION", offsets)
    successes = 0
    failures = []
    for station, label in STATIONS.items():
        for year in YEARS:
            try:
                form = urlencode({
                    "sol": "F5.1",
                    "observation_cd": station,
                    "YEAR": str(year),
                }).encode()
                _, _, result_page = get(urljoin(BASE, "pos_download.php"), form)
                result_parser = PageParser()
                result_parser.feed(result_page.decode("utf-8", "replace"))
                links = [
                    link for link in result_parser.links
                    if link and "file_download" in link
                ]
                if not links:
                    raise RuntimeError("No download link returned")
                status, headers, raw = get(urljoin(MAIN_URL, links[0]))
                if status != 200:
                    raise RuntimeError(f"HTTP {status}")
                dates = parse_pos(raw, station, year)
                print(
                    "NATIONWIDE_SAMPLE_OK",
                    station,
                    label,
                    year,
                    "rows",
                    len(dates),
                    "first",
                    min(dates).isoformat(),
                    "last",
                    max(dates).isoformat(),
                    "bytes",
                    len(raw),
                    "filename",
                    headers.get("Content-Disposition"),
                )
                successes += 1
            except Exception as error:
                failures.append((station, year, str(error)))
                print("NATIONWIDE_SAMPLE_FAIL", station, label, year, repr(error))

    print("NATIONWIDE_SAMPLE_SUMMARY", successes, "of", len(STATIONS) * len(YEARS), "successful")
    if failures:
        raise SystemExit(f"Nationwide sample probe failures: {failures}")


if __name__ == "__main__":
    main()
