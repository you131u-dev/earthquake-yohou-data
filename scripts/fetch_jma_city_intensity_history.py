#!/usr/bin/env python3
"""Fetch JMA 5-lower+ observed intensity history for selectable municipalities."""
from __future__ import annotations

import json
import re
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BASE_URL = "https://www.data.jma.go.jp/eqdb/data/shindo/"
API_URL = BASE_URL + "api/"
CITY_CATALOG_URL = BASE_URL + "js/city.json"
SOURCE_URL = BASE_URL + "index.html"
OUTPUT = Path("data/processed/jma_city_intensity_history.json")
REQUEST_INTERVAL_SECONDS = 0.5
_request_pacer_lock = threading.Lock()
_next_request_at = 0.0

INTENSITY_RANK = {
    "震度５弱": 5, "震度５強": 6, "震度６弱": 7,
    "震度６強": 8, "震度７": 9,
}


def subtract_years(value: date, years: int) -> date:
    return value.replace(year=value.year - years)


def request_bytes(url: str, data: bytes | None = None, retries: int = 3) -> bytes:
    headers = {"User-Agent": "EarthquakeYohouLab/1.0 (public-data research)"}
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    global _next_request_at
    request = urllib.request.Request(url, data=data, headers=headers)
    last_error = None
    for attempt in range(retries):
        try:
            with _request_pacer_lock:
                wait = _next_request_at - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                _next_request_at = time.monotonic() + REQUEST_INTERVAL_SECONDS
            with urllib.request.urlopen(request, timeout=90) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError) as error:
            last_error = error
            if attempt + 1 < retries:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Request failed after {retries} attempts: {url}: {last_error}")


def load_city_catalog() -> list[dict]:
    raw = request_bytes(CITY_CATALOG_URL)
    try:
        items = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError(f"JMA city catalog is not valid UTF-8 JSON: {error}") from error
    if not isinstance(items, list) or len(items) < 1000:
        raise RuntimeError("JMA city catalog is missing or unexpectedly small")
    seen = set()
    active = []
    for item in items:
        if not isinstance(item, dict):
            raise RuntimeError("JMA city catalog contains a non-object item")
        code, name = str(item.get("code", "")), item.get("name")
        if not re.fullmatch(r"\d{5}", code) or not isinstance(name, str) or not name:
            raise RuntimeError(f"Invalid JMA city selector item: {item!r}")
        if code in seen:
            raise RuntimeError(f"Duplicate JMA city selector code: {code}")
        seen.add(code)
        if item.get("disp") is True:
            active.append({"code": code, "name": name})
    if len(active) < 500:
        raise RuntimeError(f"Too few active JMA city selector items: {len(active)}")
    return active


def parse_city_response(payload: dict, city_code: str) -> list[dict]:
    rows = payload.get("res")
    if isinstance(rows, str) and "ありませんでした" in rows:
        return []
    if not isinstance(rows, list):
        raise RuntimeError(
            f"Unexpected JMA response for city {city_code}: "
            + json.dumps(payload, ensure_ascii=False)[:1500]
        )
    if len(rows) >= 1000:
        raise RuntimeError(
            f"JMA result limit reached for city {city_code}; refusing truncated data"
        )
    events = []
    seen = set()
    for row in rows:
        event_id = str(row.get("id", ""))
        observed_at = row.get("ot")
        intensity = row.get("maxS")
        if not re.fullmatch(r"\d{14}", event_id):
            raise RuntimeError(f"Invalid event ID for city {city_code}: {row!r}")
        if not isinstance(observed_at, str) or not re.match(r"^\d{4}/\d{2}/\d{2}", observed_at):
            raise RuntimeError(f"Invalid observation date for city {city_code}: {row!r}")
        if intensity not in INTENSITY_RANK:
            raise RuntimeError(f"Unexpected observed intensity for city {city_code}: {row!r}")
        if event_id in seen:
            continue
        seen.add(event_id)
        events.append({
            "event_id": event_id,
            "observed_at": observed_at,
            "epicenter": row.get("name") or "震央地名不明",
            "magnitude": row.get("mag"),
            "max_intensity_in_city": intensity,
            "national_max_intensity": row.get("maxI") or "不明",
        })
    return events


def fetch_city_events(city_code: str, start: date, end: date) -> list[dict]:
    fields = [
        ("mode", "search"),
        ("dateTimeF[]", start.isoformat()), ("dateTimeF[]", "00:00"),
        ("dateTimeT[]", end.isoformat()), ("dateTimeT[]", "23:59"),
        ("mag[]", "0.0"), ("mag[]", "9.9"),
        ("dep[]", "000"), ("dep[]", "999"),
        ("epi[]", "99"), ("pref[]", "99"),
        ("city[]", city_code), ("station[]", "99"),
        ("obsInt", "A"), ("maxInt", "1"),
        ("additionalC", "true"), ("Sort", "S0"), ("Comp", "C0"),
        ("seisCount", "false"), ("observed", "false"),
    ]
    payload = json.loads(request_bytes(API_URL, urllib.parse.urlencode(fields).encode("utf-8")).decode("utf-8"))
    return parse_city_response(payload, city_code)


def period_record(events: list[dict], start: date, end: date) -> dict:
    start_text, end_text = start.isoformat(), end.isoformat()
    selected = [
        event for event in events
        if start_text <= event["observed_at"][:10].replace("/", "-") <= end_text
    ]
    return {
        "start": start_text,
        "end": end_text,
        "event_count": len(selected),
        "events": selected,
    }


def build_dataset(
    today: date | None = None,
    cities: list[dict] | None = None,
    fetcher=fetch_city_events,
    max_workers: int = 4,
) -> dict:
    today = today or date.today()
    data_through = today - timedelta(days=2)
    start_10y, start_5y = subtract_years(data_through, 10), subtract_years(data_through, 5)
    cities = cities if cities is not None else load_city_catalog()
    if not cities:
        raise RuntimeError("No JMA city selectors available")
    if max_workers < 1 or max_workers > 8:
        raise ValueError("max_workers must be between 1 and 8")
    records = [None] * len(cities)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(fetcher, city["code"], start_10y, data_through): index
            for index, city in enumerate(cities)
        }
        completed = 0
        for future in as_completed(futures):
            index = futures[future]
            city = cities[index]
            events = future.result()
            records[index] = {
                "code": city["code"],
                "name": city["name"],
                "periods": {
                    "5y": period_record(events, start_5y, data_through),
                    "10y": period_record(events, start_10y, data_through),
                },
            }
            completed += 1
            if completed % 100 == 0 or completed == len(cities):
                print(f"Processed {completed}/{len(cities)} municipalities", flush=True)
    return {
        "schema_version": 1,
        "source": "気象庁・震度データベース検索",
        "source_url": SOURCE_URL,
        "city_catalog_url": CITY_CATALOG_URL,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_through": data_through.isoformat(),
        "criteria": {
            "intensity": "震度５弱以上",
            "periods": ["過去5年間", "過去10年間"],
            "scope_note": "気象庁の市区町村選択コードごとに、その市区町村内で観測された地震を集計。震源地が市区町村内にあることを意味しない。",
            "coverage_note": "気象庁震度データベースに登録された市区町村選択項目のうち、現在の検索画面で表示対象となる項目を収録。観測点の新設・移設・廃止や記録整備状況により、過去の観測機会は一様ではない。",
            "counting_rule": "同一市区町村内の同一地震は地震IDで1回として計上。別の市区町村でも観測された同一地震は、それぞれの市区町村で1回として計上。",
        },
        "city_count": len(records),
        "cities": records,
        "interpretation": "過去の観測回数であり、将来の発生確率・予測ではない。過去の観測回数が0回でも、今後揺れないことを意味しない。",
    }


def main() -> None:
    dataset = build_dataset()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Validated {dataset['city_count']} active city selectors; data through {dataset['data_through']}")
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
