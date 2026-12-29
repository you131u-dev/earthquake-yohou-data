#!/usr/bin/env python3
"""Fetch nationwide prefecture-level JMA observations of intensity 5-lower or greater."""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

API_URL = "https://www.data.jma.go.jp/eqdb/data/shindo/api/"
SOURCE_URL = "https://www.data.jma.go.jp/eqdb/data/shindo/index.html"
INTENSITY_5_LOWER_CODE = "A"
OUTPUT = Path("data/processed/jma_prefecture_intensity_history.json")

# Official prefecture selector codes from the JMA database's own search bundle.
PREFECTURES = [
    ("10", "北海道", "北海道"),
    ("20", "青森県", "東北"), ("21", "岩手県", "東北"),
    ("22", "宮城県", "東北"), ("23", "秋田県", "東北"),
    ("24", "山形県", "東北"), ("25", "福島県", "東北"),
    ("30", "茨城県", "関東"), ("31", "栃木県", "関東"),
    ("32", "群馬県", "関東"), ("33", "埼玉県", "関東"),
    ("34", "千葉県", "関東"), ("35", "東京都", "関東"),
    ("36", "神奈川県", "関東"),
    ("37", "新潟県", "中部"), ("38", "富山県", "中部"),
    ("39", "石川県", "中部"), ("40", "福井県", "中部"),
    ("41", "山梨県", "中部"), ("42", "長野県", "中部"),
    ("43", "岐阜県", "中部"), ("44", "静岡県", "中部"),
    ("45", "愛知県", "中部"),
    ("46", "三重県", "近畿"), ("50", "滋賀県", "近畿"),
    ("51", "京都府", "近畿"), ("52", "大阪府", "近畿"),
    ("53", "兵庫県", "近畿"), ("54", "奈良県", "近畿"),
    ("55", "和歌山県", "近畿"),
    ("56", "鳥取県", "中国"), ("57", "島根県", "中国"),
    ("58", "岡山県", "中国"), ("59", "広島県", "中国"),
    ("70", "山口県", "中国"),
    ("60", "徳島県", "四国"), ("61", "香川県", "四国"),
    ("62", "愛媛県", "四国"), ("63", "高知県", "四国"),
    ("71", "福岡県", "九州・沖縄"), ("72", "佐賀県", "九州・沖縄"),
    ("73", "長崎県", "九州・沖縄"), ("74", "熊本県", "九州・沖縄"),
    ("75", "大分県", "九州・沖縄"), ("76", "宮崎県", "九州・沖縄"),
    ("77", "鹿児島県", "九州・沖縄"), ("80", "沖縄県", "九州・沖縄"),
]
INTENSITY_RANK = {
    "震度５弱": 5, "震度５強": 6, "震度６弱": 7,
    "震度６強": 8, "震度７": 9,
}


def subtract_years(value: date, years: int) -> date:
    return value.replace(year=value.year - years)


def fetch_prefecture_events(prefecture_code: str, start: date, end: date) -> list[dict]:
    fields = [
        ("mode", "search"),
        ("dateTimeF[]", start.isoformat()), ("dateTimeF[]", "00:00"),
        ("dateTimeT[]", end.isoformat()), ("dateTimeT[]", "23:59"),
        ("mag[]", "0.0"), ("mag[]", "9.9"),
        ("dep[]", "000"), ("dep[]", "999"),
        ("epi[]", "99"), ("pref[]", prefecture_code),
        ("city[]", "99"), ("station[]", "99"),
        ("obsInt", INTENSITY_5_LOWER_CODE), ("maxInt", "1"),
        ("additionalC", "true"), ("Sort", "S0"), ("Comp", "C0"),
        ("seisCount", "false"), ("observed", "false"),
    ]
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
            f"JMA returned an unexpected response for prefecture {prefecture_code}: "
            + json.dumps(payload, ensure_ascii=False)[:2000]
        )
    if len(results) >= 1000:
        raise RuntimeError(
            f"JMA result limit reached for prefecture {prefecture_code}; "
            "refusing to publish a truncated count"
        )
    events = []
    seen = set()
    for row in results:
        event_id = str(row.get("id", ""))
        intensity = str(row.get("maxS", ""))
        if not event_id or event_id in seen:
            continue
        if intensity not in INTENSITY_RANK:
            raise RuntimeError(
                f"Unexpected prefecture intensity for {prefecture_code}: "
                + json.dumps(row, ensure_ascii=False)[:1000]
            )
        seen.add(event_id)
        events.append({
            "event_id": event_id,
            "observed_at": row.get("ot"),
            "epicenter": row.get("name"),
            "magnitude": row.get("mag"),
            "max_intensity_in_prefecture": intensity,
            "national_max_intensity": row.get("maxI", "不明"),
        })
    return events


def aggregate_events(prefecture_events: dict[str, list[dict]], names: list[str]) -> list[dict]:
    combined = {}
    for name in names:
        for event in prefecture_events.get(name, []):
            event_id = event["event_id"]
            if event_id not in combined:
                combined[event_id] = {
                    "event_id": event_id,
                    "observed_at": event["observed_at"],
                    "epicenter": event["epicenter"],
                    "magnitude": event["magnitude"],
                    "max_intensity_in_area": event["max_intensity_in_prefecture"],
                    "observed_prefectures": [name],
                    "national_max_intensity": event.get("national_max_intensity", "不明"),
                }
            else:
                item = combined[event_id]
                if name not in item["observed_prefectures"]:
                    item["observed_prefectures"].append(name)
                if INTENSITY_RANK[event["max_intensity_in_prefecture"]] > INTENSITY_RANK[item["max_intensity_in_area"]]:
                    item["max_intensity_in_area"] = event["max_intensity_in_prefecture"]
    return sorted(combined.values(), key=lambda item: item["observed_at"], reverse=True)


def period_record(events: list[dict], start: date, end: date) -> dict:
    start_text, end_text = start.isoformat(), end.isoformat()
    selected = [event for event in events if start_text <= event["observed_at"][:10].replace("/", "-") <= end_text]
    return {
        "start": start_text, "end": end_text,
        "event_count": len(selected), "events": selected,
    }


def build_dataset(today: date | None = None, fetcher=fetch_prefecture_events, delay_seconds: float = 0.15) -> dict:
    today = today or date.today()
    data_through = today - timedelta(days=2)
    start_10y = subtract_years(data_through, 10)
    start_5y = subtract_years(data_through, 5)
    prefecture_events = {}
    prefectures = {}
    for index, (code, name, region) in enumerate(PREFECTURES):
        events = fetcher(code, start_10y, data_through)
        prefecture_events[name] = events
        prefectures[name] = {
            "code": code, "region": region,
            "periods": {
                "5y": period_record(events, start_5y, data_through),
                "10y": period_record(events, start_10y, data_through),
            },
        }
        print(f"{name}: 5y={prefectures[name]['periods']['5y']['event_count']} "
              f"10y={prefectures[name]['periods']['10y']['event_count']}", flush=True)
        if index < len(PREFECTURES) - 1 and delay_seconds:
            time.sleep(delay_seconds)

    region_names = list(dict.fromkeys(region for _, _, region in PREFECTURES))
    regions = {}
    for region in region_names:
        names = [name for _, name, item_region in PREFECTURES if item_region == region]
        combined = aggregate_events(prefecture_events, names)
        regions[region] = {
            "prefectures": names,
            "periods": {
                "5y": period_record(combined, start_5y, data_through),
                "10y": period_record(combined, start_10y, data_through),
            },
        }
    all_names = [name for _, name, _ in PREFECTURES]
    national = aggregate_events(prefecture_events, all_names)
    return {
        "schema_version": 1,
        "source": "気象庁・震度データベース検索",
        "source_url": SOURCE_URL,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_through": data_through.isoformat(),
        "criteria": {
            "intensity": "震度５弱以上",
            "periods": ["過去5年間", "過去10年間"],
            "counting_rule": "同一地震は複数の観測点・都道府県で記録されても、全国・地方の集計では1回として数える。",
            "coverage_note": "各都道府県内の気象庁震度データベース登録観測点で震度５弱以上を観測した地震。観測点の新設・移設・廃止や過去記録の整備状況により、時代間比較には限界がある。",
            "scope_note": "都道府県の選択は観測した場所に基づく。震源地がその都道府県内にあることを意味しない。",
        },
        "national": {
            "periods": {
                "5y": period_record(national, start_5y, data_through),
                "10y": period_record(national, start_10y, data_through),
            },
        },
        "regions": regions,
        "prefectures": prefectures,
        "interpretation": "過去に観測された回数であり、将来の発生確率・予測ではない。過去の観測回数が0回でも、今後揺れないことを意味しない。",
    }


def main() -> None:
    dataset = build_dataset()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"National 5y={dataset['national']['periods']['5y']['event_count']} "
          f"10y={dataset['national']['periods']['10y']['event_count']}")
    print(f"Wrote {OUTPUT}; data through {dataset['data_through']}")


if __name__ == "__main__":
    main()
