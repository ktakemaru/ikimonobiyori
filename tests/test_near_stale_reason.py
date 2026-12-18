"""2026-12-18(長時間の作業 L2。仮): 近い期間で、今年の様子の日付が古いために下げた紅葉の理由は「今年の様子の情報が古い」。
先の期間も、見込みが分からず現況が古いために下げたものは同じ理由にする(8-2。本人の承認 2026-12-18)。
見込みが「過ぎている」ために下げたものは「対象の日には時期を過ぎている見込み」のまま。合成データ。通信しない。"""
import unittest
from datetime import datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB

NOW = datetime(2026, 12, 16, 22, 0, tzinfo=timezone(timedelta(hours=9)))
L = GB.cfg()["far_past_leaves"]


def rows():
    base = {"subject": "autumn_leaves", "basis": "current", "chosen": False}
    return [{**base, "name": "古い色づき", "rank": 1, "chosen": True, "outlook": "見込みは不明", "current_date": "2026-10-31"},
            {**base, "name": "新しい", "rank": 2, "outlook": "見頃の見込み", "current_date": "2026-12-14"},
            {**base, "name": "足した古い紅葉", "rank": None, "outlook": None, "current_date": "2026-10-20", "reasons": ["手元"]}]


class NearStaleReason(unittest.TestCase):
    def test_near_period_says_the_record_is_old(self):
        rs = rows()
        self.assertEqual(GB.lower_past_leaves(rs, {"periods": [["2026-12-19", "2026-12-20"]]}, NOW, GB.cfg()), 2)
        low = {r["name"]: r for r in rs if r.get("out_of_season")}
        self.assertEqual(low["古い色づき"]["not_chosen_reason"], L["reason_stale"])
        self.assertIn(L["reason_stale"], low["足した古い紅葉"]["reasons"])
        for r in low.values():
            self.assertNotIn("時期を過ぎている見込み", r.get("not_chosen_reason") or "")
            self.assertFalse(any("時期を過ぎている見込み" in x for x in r.get("reasons") or []))

    def test_far_period_old_unknown_says_the_record_is_old(self):
        rs = rows()
        GB.lower_past_leaves(rs, {"periods": [["2026-12-28", "2027-01-04"]]}, NOW, GB.cfg())
        low = {r["name"]: r for r in rs if r.get("out_of_season")}
        self.assertEqual(low["古い色づき"]["not_chosen_reason"], L["reason_stale"])
        self.assertIn(L["reason_stale"], low["足した古い紅葉"]["reasons"])

    def test_far_period_keeps_the_past_reason_for_past_outlooks(self):
        rs = rows() + [{"subject": "autumn_leaves", "basis": "current", "chosen": False, "name": "過ぎた", "rank": 3,
                        "outlook": L["past_outlooks"][0], "current_date": "2026-12-14"}]
        GB.lower_past_leaves(rs, {"periods": [["2026-12-28", "2027-01-04"]]}, NOW, GB.cfg())
        self.assertEqual(next(r for r in rs if r["name"] == "過ぎた")["not_chosen_reason"], L["reason"])

    def test_the_text_is_in_the_settings(self):
        self.assertIn("古い", L["reason_stale"])
        self.assertNotEqual(L["reason_stale"], L["reason"])


if __name__ == "__main__":
    unittest.main()
