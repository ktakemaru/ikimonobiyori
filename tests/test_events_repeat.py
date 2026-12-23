"""同じ名前の観察会が何日もあるとき(毎週の観察会など)の行と照合。合成データ(通信しない)。"""
import unittest
from datetime import date

import helpers  # noqa: F401  通信禁止

from ikimonobiyori import facility_events as FE
from ikimonobiyori import intent

TODAY = date(2026, 12, 23)


def doc():
    ev = [{"facility": "t", "kind": "観察会", "title": "試験の定例観察会", "topics": ["自然"], "date": d, "weekday_text": w, "time": "14時から15時",
           "url": "https://park.example.org/e.html"} for d, w in (("2026-12-26", "土曜"), ("2026-12-27", "日曜"), ("2027-01-09", "土曜"))]
    return {"facilities": [{"id": "t", "name": "試験の自然公園", "prefecture": "埼玉県", "approval": {"status": "approved"}}], "events": ev}


class Repeat(unittest.TestCase):
    def test_period_lists_each_day_and_passes_the_check(self):
        text = intent.compose("今週末の観察会は?", cards=[], today=TODAY, events=doc())
        self.assertIn("2026年12月26日(土)", text)
        self.assertIn("2026年12月27日(日)", text)
        self.assertNotIn("2027年1月9日", text)
        self.assertEqual(intent.check_event(text, TODAY, doc()), [])

    def test_without_period_only_the_nearest_day(self):
        ls, _ = FE.lines_for("観察会はある?", TODAY, doc())
        self.assertEqual(len(ls), 1)
        self.assertIn("2026年12月26日(土)", ls[0])
        self.assertTrue(ls[0].endswith(FE.policy()["more_dates"]))
        text = intent.compose("観察会はある?", cards=[], today=TODAY, events=doc())
        self.assertEqual(intent.check_event(text, TODAY, doc()), [])

    def test_hours_in_the_target_are_not_a_time(self):
        d = doc()
        d["events"][0]["target"] = "5時間程度歩ける方"
        text = intent.compose("観察会はある?", cards=[], today=TODAY, events=d)
        self.assertIn("5時間程度歩ける方", text)
        self.assertEqual(intent.check_event(text, TODAY, d), [])

    def test_wrong_day_and_time_are_still_rejected(self):
        text = intent.compose("今週末の観察会は?", cards=[], today=TODAY, events=doc())
        code = lambda t: {e["code"] for e in intent.check_event(t, TODAY, doc())}
        self.assertIn("event_date_mismatch", code(text.replace("2026年12月27日(日)", "2026年12月28日(月)")))
        self.assertIn("event_weekday_mismatch", code(text.replace("2026年12月27日(日)", "2026年12月27日(土)")))
        self.assertIn("event_time_mismatch", code(text.replace("14時", "13時")))


if __name__ == "__main__":
    unittest.main()
