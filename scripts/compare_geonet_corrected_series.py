#!/usr/bin/env python3
"""Investigation-only F5.1 offset-correction sign/window check for station 020862.

Uses the official correction-file convention and 10-day windows excluding event day +/- 1.
This is a single-station diagnostic, NOT a reproduction of GSI multi-baseline estimation.
No production data is changed.
"""
from datetime import date, timedelta
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from statistics import median
from urllib.parse import urlencode, urljoin
from urllib.request import Request, build_opener, HTTPCookieProcessor
import csv
import io
import math

BASE = "https://terras.gsi.go.jp/"
MAIN_URL = urljoin(BASE, "pos_main.php")
OFFSET_URL = "https://mekira.gsi.go.jp/JAPANESE/corrf5_1o.dat"
STATION = "020862"
EVENTS = [
    date(2012, 12, 3),
    date(2020, 11, 24),
    date(2022, 10, 19),
]
YEARS = sorted({event.year for event in EVENTS})
WINDOW_DAYS = 10
EXCLUDED_DAYS = 1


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
    req = Request(
        url,
        data=data,
        headers={
            "User-Agent": "EarthquakeYohouLab-investigation/1.0",
            "Referer": MAIN_URL,
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    with opener.open(req, timeout=60) as response:
        return response.status, response.headers, response.read()


def load_offsets():
    status, _, raw = get(OFFSET_URL)
    if status != 200:
        raise RuntimeError(f"Offset file HTTP {status}")
    rows = []
    for row in csv.reader(io.StringIO(raw.decode("cp932"))):
        if not row or row[0].lstrip().startswith("#") or len(row) != 9:
            continue
        sid, day_text, dx, dy, dz, *_rest, comment = row
        if sid.strip() != STATION:
            continue
        day = None if day_text == "0001/01/01" else date.fromisoformat(day_text.replace("/", "-"))
        rows.append({
            "day": day,
            "xyz": (float(dx), float(dy), float(dz)),
            "comment": comment.strip(),
        })
    if not rows:
        raise RuntimeError(f"No offset rows for station {STATION}")
    return rows


def load_station_year(year):
    payload = urlencode({"sol": "F5.1", "observation_cd": STATION, "YEAR": str(year)}).encode()
    _, _, page = get(urljoin(BASE, "pos_download.php"), payload)
    parser = PageParser()
    parser.feed(page.decode("utf-8", "replace"))
    links = [link for link in parser.links if link and "file_download" in link]
    if not links:
        raise RuntimeError(f"No download link for {STATION} {year}")
    status, headers, raw = get(urljoin(MAIN_URL, links[0]))
    if status != 200 or len(raw) < 100:
        raise RuntimeError(f"Bad coordinate download for {STATION} {year}: HTTP {status}, {len(raw)} bytes")
    text = raw.decode("utf-8", "replace")
    if f"ID           {STATION}" not in text[:1000]:
        raise RuntimeError(f"Station ID mismatch in {STATION} {year}")
    in_data = False
    values = {}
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
            day = date(int(parts[0]), int(parts[1]), int(parts[2]))
            xyz = tuple(float(v) for v in parts[4:7])
        except (ValueError, IndexError):
            continue
        values[day] = xyz
    if not values:
        raise RuntimeError(f"No daily XYZ rows in {STATION} {year}")
    print("DOWNLOADED", STATION, year, "rows", len(values), "bytes", len(raw),
          "filename", headers.get("Content-Disposition"))
    return values


def cumulative_offset(rows, day):
    """Sum GSI offset vectors through day; initial marker applies throughout."""
    total = [0.0, 0.0, 0.0]
    for row in rows:
        if row["day"] is None or row["day"] <= day:
            for i in range(3):
                total[i] += row["xyz"][i]
    return tuple(total)


def median_xyz(series, days):
    out = []
    for axis in range(3):
        samples = [series[d][axis] for d in days if d in series]
        if len(samples) < 4:
            raise RuntimeError(f"Insufficient samples: {len(samples)}")
        out.append(median(samples))
    return tuple(out)


def vec_sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def vec_add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def norm(v):
    return math.sqrt(sum(x * x for x in v))


def main():
    offsets = load_offsets()
    print("OFFSET_ROWS", [
        {"day": r["day"].isoformat() if r["day"] else "INITIAL",
         "xyz_m": r["xyz"], "comment": r["comment"]} for r in offsets
    ])
    series = {}
    for year in YEARS:
        series.update(load_station_year(year))

    for event in EVENTS:
        before_days = [event - timedelta(days=i) for i in range(WINDOW_DAYS + EXCLUDED_DAYS, EXCLUDED_DAYS, -1)]
        after_days = [event + timedelta(days=i) for i in range(EXCLUDED_DAYS + 1, WINDOW_DAYS + EXCLUDED_DAYS + 1)]
        pre_raw = median_xyz(series, before_days)
        post_raw = median_xyz(series, after_days)
        raw_step = vec_sub(post_raw, pre_raw)

        # The downloaded file is the F5.1 offset-CORRECTION file. Its XYZ values
        # are the corrections to ADD to the raw coordinate series (not offsets
        # to subtract). Verify this convention against the official GSI FAQ.
        event_row = next((r for r in offsets if r["day"] == event), None)
        if event_row is None:
            print("EVENT_SKIP", event.isoformat(), "no matching offset row")
            continue
        correction = event_row["xyz"]
        corrected_step = vec_add(raw_step, correction)
        print(
            "EVENT_RESULT",
            event.isoformat(),
            "comment", event_row["comment"],
            "samples", len(before_days), "/", len(after_days),
            "excluded_days", EXCLUDED_DAYS,
            "raw_step_xyz_m", tuple(round(x, 5) for x in raw_step),
            "listed_correction_xyz_m", correction,
            "corrected_residual_xyz_m", tuple(round(x, 5) for x in corrected_step),
            "raw_norm_mm", round(norm(raw_step) * 1000, 2),
            "residual_norm_mm", round(norm(corrected_step) * 1000, 2),
        )


if __name__ == "__main__":
    main()
