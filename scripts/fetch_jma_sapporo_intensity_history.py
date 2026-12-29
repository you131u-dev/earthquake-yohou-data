#!/usr/bin/env python3
"""Fetch official JMA observed intensity >= 5-lower records for Sapporo."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

API_URL = "https://www.data.jma.go.jp/eqdb/data/shindo/api/"
SOURCE_URL = "https://www.data.jma.go.jp/eqdb/data/shindo/index.html"
HOKKAIDO_CODE = "10"
SAPPORO_WARD_CODES = [
    "10100", "10101", "10102", "10103", "10104",
    "10105", "10106", "10107", "10108", "10110",
]
SAPPORO_WARDS = [
    "札幌中央区", "札幌北区", "札幌東区", "札幌白石区", "札幌豊平区",
    "札幌南区", "札幌西区", "札幌厚別区", "札幌手稲区", "札幌清田区",
]
TSUKISAMU_HIGASHI_STATION = "1010440"
INTENSITY_5_LOWER_CODE = "A"  # JMA search UI's code for 震度５弱以上.
OUTPUT = Path("data/processed/jma_sapporo_intensity_history.json")


def subtract_years(value: date, years: int) -> date:
    return value.replace(year=value.year - years)


def fetch_events(start: date, end: date, station_code: str | None = None) -> list[dict]:
    fields = [
        ("mode", "search"),
        ("dateTimeF[]", start.isoformat()), ("dateTimeF[]", "00:00"),
        ("dateTimeT[]", end.isoformat()), ("dateTimeT[]", "23:59"),
        ("mag[]", "0.0"), ("mag[]", "9.9"),
        ("dep[]", "000"), ("dep[]", "999"),
        ("epi[]", "99"),
        ("pref[]", HOKKAIDO_CODE),
    ]
    if station_code:
        # The JMA search UI treats an explicitly selected station as the
        # observation-area selector, overriding the city/prefecture list.
        fields.append(("station[]", station_code))
    else:
        fields.extend(("city[]", code) for code in SAPPORO_WARD_CODES)
        fields.append(("station[]", "99"))
    fields.extend([
        ("obsInt", INTENSITY_5_LOWER_CODE),
        ("maxInt", "1"),
        ("additionalC", "true"),
        ("Sort", "S0"),
        ("Comp", "C0"),
        ("seisCount", "false"),
        ("observed", "false"),
    ])
    request = urllib.request.Request(
        API_URL,
        data=urllib.parse.urlencode(fields).encode("utf-8"),
        headers={
            "User-Agent": "EarthquakeYohouLab/1.0 (public-data research)",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        payload = json.loads(response.read().decode("utf-8"))
    results = payload.get("res")
    if isinstance(results, str) and "ありませんでした" in results:
        return []
    if not isinstance(results, list):
        raise RuntimeError(
            "Unexpected JMA response; refusing to publish incomplete data: "
            + json.dumps(payload, ensure_ascii=False)[:2000]
        )
    if len(results) >= 1000:
        raise RuntimeError("JMA result limit reached (1000); refusing to publish a truncated count")
    events = []
    seen = set()
    for row in results:
        event_id = str(row.get("id", ""))
        if not event_id or event_id in seen:
            continue
        seen.add(event_id)
        events.append({
            "event_id": event_id,
            "observed_at": row.get("ot"),
            "epicenter": row.get("name"),
            "magnitude": row.get("mag"),
            "max_intensity_in_selected_area": row.get("maxS", "不明"),
            "national_max_intensity": row.get("maxI", "不明"),
        })
    return events


def build_dataset(today: date | None = None, fetcher=fetch_events) -> dict:
    today = today or date.today()
    data_through = today - timedelta(days=2)
    periods = {}
    for years in (5, 10):
        start = subtract_years(data_through, years)
        events = fetcher(start, data_through)
        periods[f"{years}y"] = {
            "start": start.isoformat(),
            "end": data_through.isoformat(),
            "event_count": len(events),
            "events": events,
        }
    station_start = subtract_years(data_through, 10)
    station_events = fetcher(station_start, data_through, TSUKISAMU_HIGASHI_STATION)
    return {
        "schema_version": 1,
        "source": "気象庁・震度データベース検索",
        "source_url": SOURCE_URL,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_through": data_through.isoformat(),
        "criteria": {
            "prefecture": "北海道",
            "city": "札幌市",
            "wards": SAPPORO_WARDS,
            "city_codes": SAPPORO_WARD_CODES,
            "intensity": "震度５弱以上",
            "counting_rule": "同一地震は札幌市内の複数観測点で記録されても1回として数える。",
            "coverage_note": "気象庁データベースに登録された札幌市内の観測点を対象。観測点の新設・移設・廃止や過去の記録整備の影響を受ける。",
        },
        "periods": periods,
        "reference_station": {
            "name": "札幌豊平区月寒東＊",
            "station_code": TSUKISAMU_HIGASHI_STATION,
            "period": {
                "start": station_start.isoformat(),
                "end": data_through.isoformat(),
                "event_count": len(station_events),
                "events": station_events,
            },
        },
        "interpretation": "過去に観測された回数であり、将来の発生確率・予測ではない。過去5年・10年の回数が0回でも、今後揺れないことを意味しない。",
    }


def main() -> None:
    dataset = build_dataset()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for key, period in dataset["periods"].items():
        print(f"Sapporo {key}: {period['event_count']} events ({period['start']} to {period['end']})")
    station = dataset["reference_station"]["period"]
    print(f"Tsukisamu-higashi: {station['event_count']} events ({station['start']} to {station['end']})")
    print(f"Wrote {OUTPUT}; data through {dataset['data_through']}")


if __name__ == "__main__":
    main()
