#!/usr/bin/env python3
"""Focused tests for the official GSI F5.1 offset file format and baseline rule.

This is investigation-only. It does not download, alter, or publish production data.
"""
from datetime import date
import csv
import io
import unittest

from geonet_offset_estimator import (
    mean_xyz,
    mean_of_23_closest_to_median,
    estimate_xyz_from_25_baselines,
    select_event_windows,
)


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


def apply_xyz_correction(raw_step, correction):
    """Apply the F5.1 correction-file vector to a raw coordinate step."""
    return tuple(a + b for a, b in zip(raw_step, correction))


def cumulative_xyz_correction(rows, station, observation_day):
    """Return the cumulative correction for one station and observation date.

    The 0001/01/01 row is the initial correction applied from the start of
    the series. Subsequent rows are added on and after their event dates.
    The GSI initial row is intended to cancel all pre-2003-09-01 offsets at
    the baseline; it must not be subtracted a second time here.
    """
    selected = [r for r in rows if r["station"] == station]
    total = [0.0, 0.0, 0.0]
    for row in selected:
        is_initial = row["day"] is None
        if is_initial or row["day"] <= observation_day:
            for i, key in enumerate(("dx", "dy", "dz")):
                total[i] += row[key]
    return tuple(total)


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
        self.assertEqual(cumulative_xyz_correction(rows, "950128", date(2003, 7, 17)), (-0.0058, 0.0023, 0.0075))
        self.assertEqual(cumulative_xyz_correction(rows, "950128", BASELINE), (0.0, 0.0, 0.0))
        self.assertEqual(cumulative_xyz_correction(rows, "950128", date(2004, 1, 1)), (0.0, 0.0, 0.0))

    def test_file_values_are_added_as_corrections_not_subtracted(self):
        raw_step = (0.0123, -0.00625, -0.0174)
        correction = (-0.0032, 0.0035, 0.0103)
        actual = apply_xyz_correction(raw_step, correction)
        expected = (0.0091, -0.00275, -0.0071)
        for got, want in zip(actual, expected):
            self.assertAlmostEqual(got, want, places=10)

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
        actual = cumulative_xyz_correction(rows, "020862", date(2021, 1, 1))
        for got, expected in zip(actual, (-0.0095, 0.0053, 0.018)):
            self.assertAlmostEqual(got, expected, places=10)
        self.assertEqual(
            cumulative_xyz_correction(rows, "020862", date(2011, 1, 1)),
            (0.0, 0.0, 0.0),
        )



class OfficialEstimatorTests(unittest.TestCase):
    def test_pre_post_window_uses_arithmetic_mean_not_median(self):
        days = list(range(10))
        values = {day: (10.0 if day == 9 else 0.0, 2.0, -4.0) for day in days}
        self.assertEqual(mean_xyz(values, days), (1.0, 2.0, -4.0))

    def test_standard_window_rejects_missing_daily_samples(self):
        days = list(range(10))
        values = {day: (1.0, 2.0, 3.0) for day in days[:-1]}
        with self.assertRaisesRegex(ValueError, "expected 10 daily samples"):
            mean_xyz(values, days)

    def test_two_outliers_can_be_on_the_same_side_of_the_median(self):
        values = [0.0] * 23 + [100.0, 101.0]
        self.assertEqual(mean_of_23_closest_to_median(values), 0.0)

    def test_componentwise_25_to_23_estimator(self):
        vectors = [(float(i), float(i), float(i)) for i in range(25)]
        estimate = estimate_xyz_from_25_baselines(vectors)
        self.assertEqual(estimate, (12.0, 12.0, 12.0))


    def test_selects_nearest_ten_available_days_within_fifty_day_window(self):
        from datetime import timedelta
        event = date(2024, 6, 15)
        values = {
            event + timedelta(days=offset): (1.0, 2.0, 3.0)
            for offset in list(range(-50, -1)) + list(range(2, 51))
            if offset not in (-2, -3, 2)
        }
        before, after = select_event_windows(values, event)
        self.assertEqual(len(before), 10)
        self.assertEqual(len(after), 10)
        self.assertEqual(before, sorted(before))
        self.assertEqual(after, sorted(after))
        self.assertTrue(all(day <= event - timedelta(days=2) for day in before))
        self.assertTrue(all(day >= event + timedelta(days=2) for day in after))
        self.assertEqual(before[-1], event - timedelta(days=4))
        self.assertEqual(after[0], event + timedelta(days=3))

    def test_select_event_windows_returns_none_when_ten_samples_unavailable(self):
        from datetime import timedelta
        event = date(2024, 6, 15)
        values = {
            event - timedelta(days=offset): (1.0, 2.0, 3.0)
            for offset in range(2, 8)
        }
        before, after = select_event_windows(values, event)
        self.assertIsNone(before)
        self.assertIsNone(after)

    def test_outlier_reducer_requires_exactly_25_baselines(self):
        with self.assertRaisesRegex(ValueError, "expected 25"):
            mean_of_23_closest_to_median([1.0] * 24)


if __name__ == "__main__":
    unittest.main(verbosity=2)
