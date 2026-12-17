"""2026-12-17 本人の決定(D13-a): 年が明けたあとの質問で、前のシーズンに終わった紅葉を「見頃はまだ先」にしない。通信なし。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import answer_plan as AP

POL = AP.load_policy()


def cand(start, end, state="状態不明", when="2026-12-12", cls="official"):
    return {"name": "試験の庭", "typical": [{"start": start, "end": end}], "current": {"state": state, "state_date": when, "source_class": cls}}


class AfterNewYear(unittest.TestCase):
    def out(self, c, d, subject="autumn_leaves"):
        return AP.outlook_of(c, AP._d(d), POL, subject)

    def test_last_season_is_past(self):
        self.assertEqual(self.out(cand("12-01", "12-31"), "2027-01-03"), "past")
        self.assertEqual(self.out(cand("11-15", "12-05"), "2027-02-01"), "past")

    def test_before_the_season_is_still_early(self):
        self.assertEqual(self.out(cand("11-15", "12-05"), "2026-09-01"), "early")
        self.assertEqual(self.out(cand("12-01", "12-31"), "2026-11-25"), "toward")

    def test_window_over_the_new_year(self):
        self.assertEqual(self.out(cand("11-20", "01-05"), "2027-01-03"), "late")
        self.assertEqual(self.out(cand("11-20", "01-05"), "2026-12-01"), "in_peak")

    def test_new_official_state_wins(self):
        self.assertEqual(self.out(cand("12-01", "12-31", "見頃", "2027-01-02"), "2027-01-03"), "late")
        self.assertEqual(self.out(cand("12-01", "12-31", "見頃", "2027-01-02", "secondary"), "2027-01-03"), "past")

    def test_other_subjects_are_unchanged(self):
        self.assertEqual(self.out(cand("12-01", "12-31"), "2027-01-03", "flowers"), "early")


if __name__ == "__main__":
    unittest.main()
