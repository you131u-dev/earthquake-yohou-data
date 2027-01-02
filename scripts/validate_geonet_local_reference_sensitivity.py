#!/usr/bin/env python3
"""Investigation-only sensitivity check for local GEONET reference baselines.

Reuses the PR's event/window and component-wise trimmed-mean diagnostic, but
reports whether 25 usable reference stations exist within progressively larger
radii. Mesh-cell centers are approximate; no production data is changed.
"""
import time
import validate_geonet_regional_multibaseline as validator

TARGETS = [
    ("関東", "93023"),
    ("中国", "950387"),
    ("九州", "950450"),
    ("沖縄", "111190"),
]
RADII_KM = (50, 100, 150, 200, 300, 500)
MAX_CANDIDATES = 45


def find_target_event(target_id, offsets):
    rows = [r for r in offsets.get(target_id, [])
            if r["day"] and validator.MIN_EVENT <= r["day"] <= validator.MAX_EVENT]
    years = sorted({r["day"].year for r in rows}, reverse=True)
    for year in years:
        try:
            series = validator.load_series(target_id, year)
            event, before, after = validator.choose_event(
                [r for r in rows if r["day"].year == year], series)
            if event:
                return series, event, before, after
        except Exception as exc:
            print("LOCAL_TARGET_YEAR_SKIP", target_id, year, repr(exc))
    return None, None, None, None


def trimmed_estimate(references):
    estimate = []
    for axis in range(3):
        values = sorted(item[2][axis] for item in references)
        estimate.append(sum(values[1:-1]) / len(values[1:-1]))
    return tuple(estimate)


def main():
    stations = validator.load_stations()
    offsets = validator.load_offsets()
    print("LOCAL_REFERENCE_CATALOG", len(stations), "stations",
          len(offsets), "offset_station_records")
    checked = 0

    for region, target_id in TARGETS:
        if target_id not in stations:
            print("LOCAL_REGION_SKIP", region, target_id, "target_missing_station_catalog")
            continue

        target_series, event_row, before, after = find_target_event(target_id, offsets)
        if not event_row:
            print("LOCAL_REGION_SKIP", region, target_id, "no_eligible_target_event")
            continue

        event = event_row["day"]
        target_position = validator.mesh_center(stations[target_id]["mesh"])
        candidates = []
        for sid, item in stations.items():
            if sid == target_id:
                continue
            distance = validator.distance_km(
                target_position, validator.mesh_center(item["mesh"]))
            candidates.append((distance, sid, item))
        candidates.sort(key=lambda item: item[0])

        accepted = []
        rejected = {}
        for distance, sid, item in candidates[:MAX_CANDIDATES]:
            if any(row["day"] and abs((row["day"] - event).days) <=
                   validator.WINDOW + validator.EXCLUDE
                   for row in offsets.get(sid, [])):
                rejected["offset_near_event"] = rejected.get("offset_near_event", 0) + 1
                continue
            try:
                reference = validator.load_series(sid, event.year)
                if any(day not in reference for day in before + after):
                    rejected["missing_window_days"] = rejected.get("missing_window_days", 0) + 1
                    continue
                delta = validator.sub(
                    validator.sub(validator.med_xyz(target_series, after),
                                  validator.med_xyz(reference, after)),
                    validator.sub(validator.med_xyz(target_series, before),
                                  validator.med_xyz(reference, before)))
                accepted.append((sid, distance, delta))
            except Exception:
                rejected["download_or_parse_error"] = rejected.get("download_or_parse_error", 0) + 1
            if len(accepted) >= 25 and accepted[-1][1] > RADII_KM[-1]:
                break

        print("LOCAL_REGION_EVENT", region, target_id, stations[target_id]["name"],
              event.isoformat(), "usable_references", len(accepted),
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
          "of", len(TARGETS))


if __name__ == "__main__":
    main()
