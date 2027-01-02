#!/usr/bin/env python3
"""Validate one alternate GEONET target in each region missed by the first pass.

Investigation-only. Candidate stations were selected by approximate mesh
centres; this applies the same 25-reference offset correction check but does
not reproduce GSI's exact internal station geometry or estimator.
"""
import json
import time
from datetime import date
from pathlib import Path
import validate_geonet_regional_multibaseline as validator

CANDIDATE_FILE = Path("geonet_alternative_candidates.json")
MAX_CANDIDATES_PER_REGION = 15
# Conservative investigation threshold, not an official GSI standard.
MAX_REFERENCE_RADIUS_KM = 200


def main():
    if not CANDIDATE_FILE.is_file():
        raise SystemExit(
            "Candidate file missing. Run probe_geonet_regional_alternatives.py first."
        )
    with CANDIDATE_FILE.open(encoding="utf-8") as source:
        candidates_by_region = json.load(source)

    stations = validator.load_stations()
    offsets = validator.load_offsets()
    print("ALTERNATIVE_VALIDATION_CATALOG", len(stations), "stations",
          len(offsets), "offset_station_records")
    coverage_regions = 0
    improved_regions = 0
    selected_regions = {}
    for region in ("関東", "中国", "九州", "沖縄"):
        candidates = candidates_by_region.get(region, [])
        if not candidates:
            print("ALTERNATIVE_REGION_NO_CANDIDATES", region)
            continue
        best_result = None
        best_candidate = None
        for candidate in candidates[:MAX_CANDIDATES_PER_REGION]:
            station_id = candidate["station_id"]
            if station_id not in stations:
                print("ALTERNATIVE_CANDIDATE_MISSING", region, station_id)
                continue
            print("ALTERNATIVE_VALIDATE_CANDIDATE", region, station_id,
                  "probe_event", candidate["event"],
                  "distance_km", candidate["distance_km"])
            try:
                result = validator.validate_region(
                    region, station_id, stations, offsets,
                    required_event=date.fromisoformat(candidate["event"]),
                    max_reference_radius_km=MAX_REFERENCE_RADIUS_KM,
                )
                if result:
                    if best_result is None or result["correction_reduces_residual"]:
                        best_result = result
                        best_candidate = candidate
                    if result["correction_reduces_residual"]:
                        break
            except Exception as exc:
                print("ALTERNATIVE_REGION_ERROR", region, station_id, repr(exc))
            time.sleep(0.2)
        if best_result:
            coverage_regions += 1
            if best_result["correction_reduces_residual"]:
                improved_regions += 1
            selected_regions[region] = {
                "station_id": best_candidate["station_id"],
                "name": best_candidate["name"],
                "event": best_candidate["event"],
                "distance_km": best_candidate["distance_km"],
                "reference_count": best_result["reference_count"],
                "farthest_reference_km": round(best_result["farthest_reference_km"], 2),
                "reference_stations": best_result["reference_stations"],
                "correction_reduces_residual": best_result["correction_reduces_residual"],
                "max_reference_radius_km": MAX_REFERENCE_RADIUS_KM,
            }
        else:
            print("ALTERNATIVE_REGION_UNRESOLVED", region,
                  "candidates_tried", min(len(candidates), MAX_CANDIDATES_PER_REGION))
    Path("geonet_alternative_validation.json").write_text(
        json.dumps(selected_regions, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("ALTERNATIVE_VALIDATED_CANDIDATE_FILE", "geonet_alternative_validation.json",
          "regions_with_local_coverage", len(selected_regions))
    print("ALTERNATIVE_REGION_BASELINE_COVERAGE_SUMMARY", "coverage_regions",
          coverage_regions, "of", 4)
    print("ALTERNATIVE_REGION_CORRECTION_IMPROVEMENT_SUMMARY", "improved_regions",
          improved_regions, "of", coverage_regions)
    if coverage_regions < 2:
        raise SystemExit("Fewer than 2 alternative regions had sufficient 25-reference coverage.")


if __name__ == "__main__":
    main()
