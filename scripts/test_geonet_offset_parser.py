#!/usr/bin/env python3
"""Focused tests for the official GSI F5.1 offset file format and baseline rule.

This is investigation-only. It does not download, alter, or publish production data.
"""
from datetime import date
import csv
import io
import unittest


BASELINE = date(2003, 9, 1)


def parse_offset_file(raw: bytes):
    text = raw.decode("cp932")
    rows = []
    for row in csv.reader(io.StringIO(text)):
        if not row or row[0].lstrip().startswith("#") or len(row) != 9:
            continue
        station, day, *values, comment = row
        if day == "0001/01/01":
            event_day = None  # official initial-offset marker, not a literal date
        else:
            y, m, d = map(int, day.split("/"))
            event_day = date(y, m, d)
        rows.append({
            "station": station.strip(),
            "day": event_day,
            "dx": float(values[0]),
            "dy": float(values[1]),
            "dz": float(values[2]),
            "db": float(values[3]),
            "dl": float(values[4]),
            "dh": float(values[5]),
            "comment": comment.strip(),
        })
    return rows


def cumulative_xyz_correction(rows, station, observation_day):
    """Return XYZ correction relative to GSI's 2003-09-01 zero baseline.

    The 0001/01/01 row is the initial offset. Corrections are applied from the
    event day onward. All pre-baseline corrections are subtracted so that the
    cumulative correction is zero at the baseline.
    """
    selected = [r for r in rows if r["station"] == station]
    total_before_baseline = [0.0, 0.0, 0.0]
    total_through_observation = [0.0, 0.0, 0.0]
    for row in selected:
        vector = (row["dx"], row["dy"], row["dz"])
        is_initial = row["day"] is None
        if is_initial or row["day"] < BASELINE:
            for i in range(3):
                total_before_baseline[i] += vector[i]
        if is_initial or (row["day"] is not None and row["day"] <= observation_day):
            for i in range(3):
                total_through_observation[i] += vector[i]
    return tuple(total_through_observation[i] - total_before_baseline[i] for i in range(3))


class OffsetFileTests(unittest.TestCase):
    def test_cp932_and_initial_offset_marker(self):
        raw = (
            "#corr.datF5.1\n#更新日 2026-12-18\n"
            "#site,day,dx,dy,dz,db,dl,dh,comment\n"
            "950128,0001/01/01,-0.0058,0.0023,0.0075,0,0,0.0095,Z\n"
            "950128,2003/07/18,0.0058,-0.0023,-0.0075,0,0,-0.0095,A1\n"
        ).encode("cp932")
        rows = parse_offset_file(raw)
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[0]["day"])
        self.assertEqual(rows[0]["comment"], "Z")

    def test_baseline_zero_after_prebaseline_offsets_cancel(self):
        rows = [
            {"station": "950128", "day": None, "dx": -0.0058, "dy": 0.0023, "dz": 0.0075},
            {"station": "950128", "day": date(2003, 7, 18), "dx": 0.0058, "dy": -0.0023, "dz": -0.0075},
        ]
        self.assertEqual(cumulative_xyz_correction(rows, "950128", BASELINE), (0.0, 0.0, 0.0))
        self.assertEqual(cumulative_xyz_correction(rows, "950128", date(2004, 1, 1)), (0.0, 0.0, 0.0))

    def test_postbaseline_corrections_accumulate_and_are_station_specific(self):
        rows = [
            {"station": "020862", "day": date(2012, 12, 3), "dx": -0.0032, "dy": 0.0035, "dz": 0.0103},
            {"station": "020862", "day": date(2020, 11, 24), "dx": -0.0063, "dy": 0.0018, "dz": 0.0077},
            {"station": "OTHER", "day": date(2015, 1, 1), "dx": 9.0, "dy": 9.0, "dz": 9.0},
        ]
        self.assertEqual(
            cumulative_xyz_correction(rows, "020862", date(2015, 1, 1)),
            (-0.0032, 0.0035, 0.0103),
        )
        self.assertEqual(
            cumulative_xyz_correction(rows, "020862", date(2021, 1, 1)),
            (-0.0095, 0.0053, 0.018),
        )
        self.assertEqual(
            cumulative_xyz_correction(rows, "020862", date(2011, 1, 1)),
            (0.0, 0.0, 0.0),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
