"""日付つきの種の質問の地域の組と、先の期間で時期を過ぎた紅葉を下げること(2026-12-16 夜)。通信なし。"""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB

NOW = datetime(2026, 12, 16, 22, 0, tzinfo=timezone(timedelta(hours=9)))


class SpeciesDatedGroup(unittest.TestCase):
    def test_group_is_filled(self):
        with tempfile.TemporaryDirectory() as t:
            doc = GB.build("2月の週末、梅を見たい", now=NOW, env={"IKIMONOBIYORI_DATA_DIR": t})
        rows = [r for r in doc["candidates"] if r.get("basis") == "species" and r.get("prefecture")]
        self.assertTrue(rows)
        for r in rows:
            self.assertEqual(r["group"], GB._group_of(r["prefecture"], GB.cfg()), r["name"])


class FarPastLeaves(unittest.TestCase):
    def rows(self):
        base = {"subject": "autumn_leaves", "basis": "current", "chosen": False}
        return [{**base, "name": "古い色づき", "rank": 1, "chosen": True, "outlook": "見込みは不明", "current_date": "2026-10-31", "score": 22.0},
                {**base, "name": "過ぎた", "rank": 2, "outlook": "見頃を過ぎている見込み", "current_date": "2026-12-10"},
                {**base, "name": "終盤", "rank": 3, "outlook": "終盤の見込み", "current_date": "2026-12-12"},
                {**base, "name": "花", "subject": "flowers", "rank": 1, "outlook": "見込みは不明", "current_date": "2026-10-31"},
                {**base, "name": "足した紅葉", "rank": None, "outlook": None, "current_date": "2026-12-04", "reasons": ["手元"]}]

    def test_far_period_lowers_without_dropping(self):
        rows = self.rows()
        n = GB.lower_past_leaves(rows, {"periods": [["2026-12-28", "2027-01-04"]]}, NOW, GB.cfg())
        self.assertEqual(n, 3)
        self.assertEqual([r["name"] for r in rows], ["終盤", "花", "古い色づき", "過ぎた", "足した紅葉"])
        self.assertEqual((rows[2]["rank"], rows[2]["score"], rows[2]["chosen"], rows[2]["out_of_season"]), (1, 22.0, False, True))
        # 2026-12-18 本人の承認(8-2): 見込みが分からず現況が古いために下げたものは「今年の様子の情報が古い」(前は「時期を過ぎている見込み」)
        self.assertIn("今年の様子の情報が古い", GB._cand_md({"group": "", "prefecture": "", "city": "", **rows[4]}))
        self.assertEqual(rows[3]["not_chosen_reason"], GB.cfg()["far_past_leaves"]["reason"])     # 見込みが「過ぎている」ものは今までどおり

    def test_near_period_lowers_only_old_records_and_leaves_only_is_unchanged(self):
        # 2026-12-17 本人の決定(D15): 近い期間でも、現況が 30 日以上前の紅葉(10/31)はうしろへ下げる(前は「近い期間は変えない」)。ほかは変えない
        rows = self.rows()
        self.assertEqual(GB.lower_past_leaves(rows, {"periods": [["2026-12-19", "2026-12-20"]]}, NOW, GB.cfg()), 1)
        self.assertEqual([r["name"] for r in rows], ["過ぎた", "終盤", "花", "足した紅葉", "古い色づき"])
        self.assertEqual(rows[:4], self.rows()[1:])
        self.assertEqual((rows[4]["rank"], rows[4]["score"], rows[4]["chosen"], rows[4]["out_of_season"]), (1, 22.0, False, True))
        only = [r for r in self.rows() if r["name"] in ("古い色づき", "過ぎた")]
        self.assertEqual(GB.lower_past_leaves(only, {"periods": [["2026-12-28"]]}, NOW, GB.cfg()), 0)
        self.assertTrue(only[0]["chosen"])


class NearBoundary(unittest.TestCase):
    def test_thirty_days_is_the_line_and_the_outlook_does_not_matter(self):
        base = {"subject": "autumn_leaves", "basis": "current", "chosen": True, "outlook": "見頃を過ぎている見込み"}
        rows = [{**base, "name": "30日前", "current_date": "2026-11-19"}, {**base, "name": "29日前", "current_date": "2026-11-20"},
                {**base, "name": "日付なし", "current_date": None}, {**base, "name": "例年だけ", "basis": "typical", "current_date": None}]
        self.assertEqual(GB.lower_past_leaves(rows, {"periods": [["2026-12-19", "2026-12-20"]]}, NOW, GB.cfg()), 1)
        self.assertEqual([r["name"] for r in rows], ["29日前", "日付なし", "例年だけ", "30日前"])


if __name__ == "__main__":
    unittest.main()
