import unittest
from datetime import date

from scripts.fetch_jma_city_intensity_history import (
    build_dataset, parse_city_response, period_record,
)


class JMACityIntensityHistoryTests(unittest.TestCase):
    def test_parse_empty_response_as_zero_events(self):
        payload = {"res": "検索結果地震数 ： ありませんでした"}
        self.assertEqual(parse_city_response(payload, "10104"), [])

    def test_parse_city_scoped_intensity(self):
        payload = {"res": [{
            "id": "20180906030759", "ot": "2018/09/06 03:07:59.3",
            "name": "胆振地方中東部", "mag": "6.7",
            "maxI": "震度７", "maxS": "震度５弱",
        }]}
        events = parse_city_response(payload, "10104")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["max_intensity_in_city"], "震度５弱")
        self.assertEqual(events[0]["national_max_intensity"], "震度７")

    def test_reject_truncated_results(self):
        with self.assertRaises(RuntimeError):
            parse_city_response({"res": [{}] * 1000}, "10104")

    def test_period_windows(self):
        events = [
            {"event_id": "a", "observed_at": "2022/01/01 00:00:00"},
            {"event_id": "b", "observed_at": "2020/01/01 00:00:00"},
        ]
        period = period_record(events, date(2021, 1, 1), date(2023, 1, 1))
        self.assertEqual(period["event_count"], 1)
        self.assertEqual(period["events"][0]["event_id"], "a")

    def test_build_dataset_preserves_city_scope(self):
        def fake_fetcher(code, start, end):
            return [{
                "event_id": code, "observed_at": "2026/01/01 00:00:00",
                "max_intensity_in_city": "震度５弱",
            }] if code == "10104" else []
        data = build_dataset(
            today=date(2026, 12, 29),
            cities=[{"code": "10104", "name": "札幌豊平区"},
                    {"code": "22200", "name": "仙台青葉区"}],
            fetcher=fake_fetcher, delay_seconds=0,
        )
        self.assertEqual(data["city_count"], 2)
        self.assertEqual(data["cities"][0]["periods"]["10y"]["event_count"], 1)
        self.assertEqual(data["cities"][1]["periods"]["10y"]["event_count"], 0)


if __name__ == "__main__":
    unittest.main()
