"""2026-12-18(長時間の作業 L1): 資料の候補の「選んだ」は対象ごとに付ける。合成データ。通信しない。
同じ名前の名所が紅葉と花の両方にあるとき(旧古河庭園など)、花で選んだのに、紅葉の行(過ぎている見込み)に「選んだ」が付いていた。"""
import json
import tempfile
import unittest
from pathlib import Path

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB

C = {"max_candidates": 2}


def leaves_row(name, rank, outlook="past"):
    return {"name": name, "rank": rank, "subject": "autumn_leaves", "outlook_label": outlook, "score": 0}


def flowers_row(name, rank):
    return {"name": name, "rank": rank, "subject": "flowers", "outlook_label": "unknown", "score": 1}


def plan_of(leaves, flowers, picks, top_picks=None):
    """本物の計画(build_all)と同じ形: 上の段に全部の対象をまとめた順位(紅葉が先)と全体のおすすめ、対象ごとの段に順位と選び。
    top_picks: 全体のおすすめ(省くと picks と同じ)。対象ごとに選んでも、全体のおすすめに入らないことがある"""
    return {"subject": "all", "ranking": leaves + flowers, "picks": picks if top_picks is None else top_picks,
            "subjects": {"autumn_leaves": {"subject": "autumn_leaves", "ranking": leaves, "picks": [p for p in picks if p["subject"] == "autumn_leaves"]},
                         "flowers": {"subject": "flowers", "ranking": flowers, "picks": [p for p in picks if p["subject"] == "flowers"]}}}


def rows_of(plan):
    with tempfile.TemporaryDirectory() as d:
        Path(d, "answer_plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        rows, _picks, _extra = GB._candidates(d, C)
    return rows


class ChosenBySubject(unittest.TestCase):
    def test_a_flower_pick_does_not_mark_the_leaves_row(self):
        plan = plan_of([leaves_row("庭園A", 1), leaves_row("公園B", 2), leaves_row("庭園C", 3)],
                       [flowers_row("園D", 1), flowers_row("庭園C", 2)],
                       [{"name": "庭園C", "subject": "flowers"}], top_picks=[])
        rows = rows_of(plan)
        c = [r for r in rows if r["name"] == "庭園C"]
        self.assertEqual(len(c), 1)                          # 同じ名前は 1 行のまま
        self.assertEqual(c[0]["subject"], "flowers")         # 選んだのは花の行
        self.assertTrue(c[0]["chosen"])
        self.assertFalse(any(r["chosen"] for r in rows if r["subject"] == "autumn_leaves"))

    def test_the_chosen_row_replaces_an_unchosen_row_of_the_same_name(self):
        plan = plan_of([leaves_row("庭園C", 1), leaves_row("公園B", 2)],
                       [flowers_row("園D", 1), flowers_row("庭園C", 2)],
                       [{"name": "庭園C", "subject": "flowers"}])
        rows = rows_of(plan)
        self.assertEqual([r["name"] for r in rows][:2], ["庭園C", "公園B"])     # 位置はそのまま
        self.assertEqual(rows[0]["subject"], "flowers")
        self.assertTrue(rows[0]["chosen"])

    def test_a_pick_of_the_same_subject_is_chosen_as_before(self):
        plan = plan_of([leaves_row("庭園A", 1, "in_peak"), leaves_row("公園B", 2)], [flowers_row("園D", 1)],
                       [{"name": "庭園A", "subject": "autumn_leaves"}, {"name": "園D", "subject": "flowers"}])
        rows = rows_of(plan)
        self.assertEqual({r["name"] for r in rows if r["chosen"]}, {"庭園A", "園D"})


if __name__ == "__main__":
    unittest.main()
