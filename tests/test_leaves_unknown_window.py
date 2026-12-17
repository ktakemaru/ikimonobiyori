"""2026-12-18 本人の決定(9 番): 例年の時期のデータが無い紅葉の名所も、仮の時期(10 月上旬〜12 月中旬)を過ぎていれば「過ぎている見込み」。通信なし。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import answer_plan as AP

POL = AP.load_policy()


def cand(state=None, when=None, cls="official", relation=None):
    c = {"name": "試験の公園", "typical": []}
    if state:
        c["current"] = {"state": state, "state_date": when, "source_class": cls}
    if relation:
        c["relation"] = relation
    return c


class UnknownWindow(unittest.TestCase):
    def out(self, c, d, subject="autumn_leaves"):
        return AP.outlook_of(c, AP._d(d), POL, subject)

    def test_value_is_in_the_policy_and_provisional(self):
        pw = POL["outlook"]["leaves_provisional_window"]
        self.assertEqual((pw["start"], pw["end"], pw["source"], pw["provisional"]), ("10-01", "12-20", None, True))

    def test_after_new_year_is_past(self):
        for d in ("2027-01-03", "2027-03-01", "2027-05-01"):
            self.assertEqual(self.out(cand(), d), "past", d)
        self.assertEqual(self.out(cand("色づき始め", "2026-10-31"), "2027-01-03"), "past")     # 古い現況も同じ

    def test_late_december_is_past(self):
        self.assertEqual(self.out(cand(), "2026-12-26"), "past")

    def test_inside_or_before_the_window_is_unchanged(self):
        for d in ("2027-05-20", "2026-07-01", "2026-09-20", "2026-11-15", "2026-12-20"):     # 5 月中ごろからは次のシーズンの前
            self.assertEqual(self.out(cand(), d), "unknown", d)

    def test_new_current_still_wins(self):
        self.assertEqual(self.out(cand("見頃", "2027-01-01", relation="in_peak"), "2027-01-03"), "in_peak")
        self.assertEqual(self.out(cand("色づき始め", "2026-12-28"), "2027-01-03"), "toward")

    def test_a_known_window_is_unchanged(self):
        c = {"name": "試験の庭", "typical": [{"start": "11-20", "end": "01-05"}]}
        self.assertEqual(self.out(c, "2027-01-03"), "late")

    def test_other_subjects_are_unchanged(self):
        self.assertEqual(self.out(cand(), "2027-01-03", "flowers"), "unknown")


if __name__ == "__main__":
    unittest.main()
