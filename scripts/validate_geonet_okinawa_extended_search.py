"""Extended-radius-pool diagnostic for the best Okinawa candidate.

Still requires 25 usable references within 200 km. Only the number of nearby
candidate stations searched is expanded; the distance acceptance criterion is
not relaxed. Investigation-only; writes only a temporary validation JSON.
"""
import json
from datetime import date
from pathlib import Path
import validate_geonet_regional_multibaseline as validator

REGION = "沖縄"
TARGET_ID = "960738"
EVENT = date(2020, 11, 25)
MAX_REFERENCE_RADIUS_KM = 200
MAX_REFERENCE_CANDIDATES = 90
VALIDATED_FILE = Path("geonet_alternative_validation.json")
CANDIDATE_FILE = Path("geonet_alternative_candidates.json")


def main():
    stations = validator.load_stations()
    offsets = validator.load_offsets()
    if TARGET_ID not in stations:
        raise SystemExit(f"Target station missing: {TARGET_ID}")
    if not CANDIDATE_FILE.is_file():
        raise SystemExit("Alternative candidate file missing.")
    with CANDIDATE_FILE.open(encoding="utf-8") as source:
        candidates = json.load(source).get(REGION, [])
    candidate_info = next(
        (item for item in candidates
         if item["station_id"] == TARGET_ID and item["event"] == EVENT.isoformat()),
        None,
    )
    if candidate_info is None:
        raise SystemExit("Pinned Okinawa candidate is absent from this probe run.")
    result = validator.validate_region(
        REGION, TARGET_ID, stations, offsets,
        required_event=EVENT,
        max_reference_radius_km=MAX_REFERENCE_RADIUS_KM,
        max_reference_candidates=MAX_REFERENCE_CANDIDATES,
    )
    if not result:
        print("OKINAWA_EXTENDED_SEARCH_RESULT", "unresolved",
              "station", TARGET_ID, "event", EVENT.isoformat(),
              "radius_km", MAX_REFERENCE_RADIUS_KM,
              "candidate_pool", MAX_REFERENCE_CANDIDATES)
        return
    candidate = {
        "station_id": TARGET_ID,
        "name": candidate_info["name"],
        "event": EVENT.isoformat(),
        "distance_km": candidate_info["distance_km"],
        "reference_count": result["reference_count"],
        "farthest_reference_km": round(result["farthest_reference_km"], 2),
        "reference_stations": result["reference_stations"],
        "correction_reduces_residual": result["correction_reduces_residual"],
        "max_reference_radius_km": MAX_REFERENCE_RADIUS_KM,
    }
    selected = {}
    if VALIDATED_FILE.is_file():
        with VALIDATED_FILE.open(encoding="utf-8") as source:
            selected = json.load(source)
    selected[REGION] = candidate
    VALIDATED_FILE.write_text(
        json.dumps(selected, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("OKINAWA_EXTENDED_SEARCH_RESULT", "passed",
          "station", TARGET_ID, "event", EVENT.isoformat(),
          "reference_count", result["reference_count"],
          "farthest_reference_km", round(result["farthest_reference_km"], 2))


if __name__ == "__main__":
    main()
