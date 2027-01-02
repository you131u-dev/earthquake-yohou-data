#!/usr/bin/env python3
"""Sensitivity-check only the alternate targets that passed the local-radius gate.

Uses the exact candidate event date selected by validate_geonet_alternative_regions.
Mesh-cell centres are approximate; no production data is changed.
"""
import json
import time
from datetime import date
from pathlib import Path
import validate_geonet_regional_multibaseline as validator
from geonet_offset_estimator import estimate_xyz_from_25_baselines

VALIDATED_FILE = Path("geonet_alternative_validation.json")
RADII_KM = (50, 100, 150, 200)


def find_target_event(target_id, required_event, offsets):
    rows = [r for r in offsets.get(target_id, []) if r["day"] == required_event]
    if not rows:
        print("LOCAL_TARGET_EVENT_MISSING", target_id, required_event.isoformat())
        return None, None, None, None
    try:
        series = validator.load_series(target_id, required_event.year)
        event, before, after = validator.choose_event(
            rows, series, required_event=required_event
        )
        if event:
            return series, event, before, after
    except Exception as exc:
        print("LOCAL_TARGET_YEAR_SKIP", target_id, required_event.year, repr(exc))
    return None, None, None, None


def trimmed_estimate(references):
    return estimate_xyz_from_25_baselines([item[2] for item in references])


def main():
    if not VALIDATED_FILE.is_file():
        raise SystemExit("Validated candidate file missing; run validate_geonet_alternative_regions.py first.")
    with VALIDATED_FILE.open(encoding="utf-8") as source:
        targets = json.load(source)
    stations = validator.load_stations()
    offsets = validator.load_offsets()
    print("LOCAL_REFERENCE_CATALOG", len(stations), "stations",
          len(offsets), "offset_station_records")
    checked = 0

    for region, candidate in targets.items():
        target_id = candidate["station_id"]
        required_event = date.fromisoformat(candidate["event"])
        if target_id not in stations:
            print("LOCAL_REGION_SKIP", region, target_id, "target_missing_station_catalog")
            continue

        target_series, event_row, before, after = find_target_event(target_id, required_event, offsets)
        if not event_row:
            print("LOCAL_REGION_SKIP", region, target_id, "no_eligible_target_event")
            continue

        event = event_row["day"]
        accepted = []
        rejected = {}
        for reference_item in candidate["reference_stations"]:
            sid = reference_item["station_id"]
            distance = float(reference_item["distance_km"])
            try:
                reference = validator.load_series(sid, event.year)
                if any(day not in reference for day in before + after):
                    rejected["missing_window_days"] = rejected.get("missing_window_days", 0) + 1
                    continue
                delta = validator.sub(
                    validator.sub(validator.mean_xyz(target_series, after),
                                  validator.mean_xyz(reference, after)),
                    validator.sub(validator.mean_xyz(target_series, before),
                                  validator.mean_xyz(reference, before)))
                accepted.append((sid, distance, delta))
            except Exception:
                rejected["download_or_parse_error"] = rejected.get("download_or_parse_error", 0) + 1

        print("LOCAL_REGION_EVENT", region, target_id, stations[target_id]["name"],
              event.isoformat(), "usable_references", len(accepted),
              "validation_farthest_reference_km", candidate["farthest_reference_km"],
              "rejected", rejected)
        for radius in RADII_KM:
            selected = [item for item in accepted if item[1] <= radius][:25]
            if len(selected) < 25:
                print("LOCAL_RADIUS_INSUFFICIENT", region, target_id,
                      "radius_km", radius, "usable", len(selected), "needed", 25)
                continue
            estimate = trimmed_estimate(selected)
            correction = event_row["xyz"]
            residual = tuple(estimate[i] + correction[i] for i in range(3))
            print("LOCAL_RADIUS_RESULT", region, target_id, "event", event.isoformat(),
                  "radius_km", radius, "reference_count", len(selected),
                  "nearest_km", round(selected[0][1], 2),
                  "farthest_km", round(selected[-1][1], 2),
                  "estimate_norm_mm", round(validator.norm(estimate), 3),
                  "residual_norm_mm", round(validator.norm(residual), 3),
                  "residual_smaller", validator.norm(residual) < validator.norm(estimate))
        checked += 1
        time.sleep(0.2)

    print("LOCAL_REFERENCE_SENSITIVITY_SUMMARY", "targets_checked", checked,
          "of", len(targets))


if __name__ == "__main__":
    main()
