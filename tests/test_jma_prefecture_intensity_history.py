import unittest
from datetime import date

from scripts.fetch_jma_prefecture_intensity_history import (
    PREFECTURES, aggregate_events, build_dataset, period_record,
)


class JMAPrefectureIntensityHistoryTests(unittest.TestCase):
    def test_all_47_prefectures_are_covered_once(self):
        names = [name for _, name, _ in PREFECTURES]
        self.assertEqual(len(names), 47)
        self.assertEqual(len(set(names)), 47)

    def test_aggregate_deduplicates_same_event_across_prefectures(self):
        event_a = {
            "event_id": "e1", "observed_at": "2020/01/01 00:00:00",
            "epicenter": "test", "magnitude": "5.0",
            "max_intensity_in_prefecture": "震度５弱",
            "national_max_intensity": "震度６弱",
        }
        event_b = {**event_a, "max_intensity_in_prefecture": "震度６弱"}
        result = aggregate_events({"東京都": [event_a], "神奈川県": [event_b]}, ["東京都", "神奈川県"])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["observed_prefectures"], ["東京都", "神奈川県"])
        self.assertEqual(result[0]["max_intensity_in_area"], "震度６弱")

    def test_period_filters_by_observation_date(self):
        events = [
            {"event_id": "a", "observed_at": "2022/01/01 00:00:00"},
            {"event_id": "b", "observed_at": "2020/01/01 00:00:00"},
        ]
        self.assertEqual(period_record(events, date(2021, 1, 1), date(2023, 1, 1))["event_count"], 1)

    def test_build_dataset_creates_47_prefectures_and_8_regions(self):
        def fake_fetcher(code, start, end):
            return [{
                "event_id": "shared-event", "observed_at": "2026/01/01 00:00:00",
                "epicenter": "test", "magnitude": "5.0",
                "max_intensity_in_prefecture": "震度５弱",
                "national_max_intensity": "震度５弱",
            }] if code in {"10", "20"} else []
        data = build_dataset(today=date(2026, 12, 29), fetcher=fake_fetcher, delay_seconds=0)
        self.assertEqual(len(data["prefectures"]), 47)
        self.assertEqual(len(data["regions"]), 8)
        self.assertEqual(data["national"]["periods"]["10y"]["event_count"], 1)
        self.assertEqual(data["regions"]["東北"]["periods"]["10y"]["event_count"], 1)


if __name__ == "__main__":
    unittest.main()
