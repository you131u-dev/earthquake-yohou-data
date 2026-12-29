#!/usr/bin/env python3
"""Validate one alternate GEONET target in each region missed by the first pass.

Investigation-only. Candidate stations were selected by approximate mesh
centres; this applies the same 25-reference offset correction check but does
not reproduce GSI's exact internal station geometry or estimator.
"""
import time
import validate_geonet_regional_multibaseline as validator

ALTERNATIVES = [
    ("関東", "93023"),
    ("中国", "950387"),
    ("九州", "950450"),
    ("沖縄", "111190"),
]

def main():
    stations = validator.load_stations()
    offsets = validator.load_offsets()
    print("ALTERNATIVE_VALIDATION_CATALOG", len(stations), "stations",
          len(offsets), "offset_station_records")
    passed = 0
    for region, station_id in ALTERNATIVES:
        try:
            if validator.validate_region(region, station_id, stations, offsets):
                passed += 1
        except Exception as exc:
            print("ALTERNATIVE_REGION_ERROR", region, station_id, repr(exc))
        time.sleep(0.2)
    print("ALTERNATIVE_REGIONAL_VALIDATION_SUMMARY", "passed", passed,
          "of", len(ALTERNATIVES))
    if passed < 2:
        raise SystemExit("Fewer than 2 alternate regional checks passed.")

if __name__ == "__main__":
    main()
