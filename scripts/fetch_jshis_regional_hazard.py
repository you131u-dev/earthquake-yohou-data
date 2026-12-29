#!/usr/bin/env python3
"""Fetch J-SHIS 2024 hazard probabilities at regional reference-city points.

Each returned value describes one 250 m mesh containing the reference coordinate.
It is NOT a prefecture-wide or region-wide average and must be displayed as a
reference point only.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API_ROOT = "https://www.j-shis.bosai.go.jp/map/api/pshm/Y2024/AVR/TTL_MTTL/meshinfo.geojson"
SOURCE_URL = "https://www.j-shis.bosai.go.jp/api-pshm-meshinfo"
TERMS_URL = "https://www.j-shis.bosai.go.jp/agreement"
ATTRIBUTES = ("T30_I45_PS", "T30_I50_PS", "T30_I55_PS", "T30_I60_PS")

# One reference point per region. Coordinates are approximate city-centre
# locations and are not intended to represent the full region.
REFERENCE_POINTS = (
    {"region": "北海道", "prefecture": "北海道", "city": "札幌市", "longitude": 141.3545, "latitude": 43.0621},
    {"region": "東北", "prefecture": "宮城県", "city": "仙台市", "longitude": 140.8721, "latitude": 38.2682},
    {"region": "関東", "prefecture": "東京都", "city": "東京都庁周辺", "longitude": 139.6917, "latitude": 35.6895},
    {"region": "中部", "prefecture": "愛知県", "city": "名古屋市", "longitude": 136.9066, "latitude": 35.1815},
    {"region": "近畿", "prefecture": "大阪府", "city": "大阪市", "longitude": 135.5023, "latitude": 34.6937},
    {"region": "中国", "prefecture": "広島県", "city": "広島市", "longitude": 132.4553, "latitude": 34.3853},
    {"region": "四国", "prefecture": "香川県", "city": "高松市", "longitude": 134.0434, "latitude": 34.3428},
    {"region": "九州・沖縄", "prefecture": "福岡県", "city": "福岡市", "longitude": 130.4017, "latitude": 33.5902},
    {"region": "九州・沖縄", "prefecture": "沖縄県", "city": "那覇市", "longitude": 127.6809, "latitude": 26.2124},
)


def fetch_point(point: dict, opener=urlopen) -> dict:
    query = urlencode({
        "position": f"{point['longitude']},{point['latitude']}",
        "epsg": "4326",
    })
    url = f"{API_ROOT}?{query}"
    request = Request(url, headers={"User-Agent": "EarthquakeYohouLab/1.0 (public-data research)"})
    last_error = None
    for attempt in range(3):
        try:
            with opener(request, timeout=25) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if payload.get("status") != "Success":
                raise ValueError(f"J-SHIS API returned {payload.get('status')}: {payload.get('error')}")
            features = payload.get("features")
            if not isinstance(features, list) or len(features) != 1:
                raise ValueError("Expected exactly one 250 m mesh feature")
            properties = features[0].get("properties") or {}
            values = {}
            for attribute in ATTRIBUTES:
                raw = properties.get(attribute)
                value = float(raw)
                if not 0 <= value <= 1:
                    raise ValueError(f"Invalid probability for {attribute}: {raw}")
                values[attribute] = value
            return {
                **point,
                "meshcode": properties.get("meshcode"),
                "probabilities": values,
            }
        except HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            last_error = RuntimeError(f"HTTP {exc.code}: {body[:500]}")
            if attempt < 2:
                time.sleep(2 ** attempt)
        except (URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Failed to fetch {point['region']} / {point['city']}: {last_error}")


def build_dataset(opener=urlopen) -> dict:
    records = []
    for point in REFERENCE_POINTS:
        records.append(fetch_point(point, opener=opener))
        time.sleep(0.2)
    return {
        "schema_version": 1,
        "source": "防災科学技術研究所・J-SHIS",
        "source_url": SOURCE_URL,
        "terms_url": TERMS_URL,
        "model_version": "Y2024",
        "probability_case": "AVR",
        "earthquake_code": "TTL_MTTL",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "interpretation": "各値は地域代表地点の座標を含む約250mメッシュの値。地方全体の平均・代表値ではない。",
        "probability_attributes": {
            "T30_I45_PS": "今後30年間に震度5弱以上となる確率",
            "T30_I50_PS": "今後30年間に震度5強以上となる確率",
            "T30_I55_PS": "今後30年間に震度6弱以上となる確率",
            "T30_I60_PS": "今後30年間に震度6強以上となる確率",
        },
        "records": records,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="data/processed/jshis_regional_hazard.json")
    args = parser.parse_args()
    dataset = build_dataset()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(dataset['records'])} validated J-SHIS reference meshes to {output}")


if __name__ == "__main__":
    main()
