"""2026-12-15(本人の決定。12/15 の報告 9章 12番): 「カモを見に行きたい」で候補の行の対象が空になる件。通信しない。
原因: 日付を言わない「見に行きたい」は今週末と来週末の 2 つの期間の計画になり、まとめの順位の行に対象が無かった(「カモ」の語の問題ではない)。
1. 期間が 2 つの計画でも、節の対象が 1 つなら候補の行の対象はその対象(birds)。
2. 「鴨」は質問の対象の語としてだけ「カモ」と読む(写真の代表の種・カードの照合の表には入れない)。「鴨川」「真鴨」「鴨居」は書き換えない。
3. 「シギを見たい」は野鳥の質問。"""
import unittest
from datetime import datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import answer_plan as AP
from ikimonobiyori import answer_run as AR
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import species_alias as SA

NOW = datetime(2026, 12, 15, 10, 0, tzinfo=timezone(timedelta(hours=9)))


class PeriodsPlanSubject(unittest.TestCase):
    def plan(self, inner=("birds", "birds")):
        rows = [{"rank": 1, "name": "試験の池", "subject": None}, {"rank": 2, "name": "試験の干潟", "subject": None}]
        return {"subject": "periods", "ranking": rows, "picks": [],
                "segments": [{"heading": "12/19・12/20のおすすめ", "key": "p1", "plan": {"subject": inner[0], "ranking": rows, "picks": []}},
                             {"heading": "12/26・12/27のおすすめ", "key": "p2", "plan": {"subject": inner[1], "ranking": rows, "picks": []}}]}

    def test_top_ranking_takes_the_single_segment_subject(self):
        parts = GB._plan_parts(self.plan())
        self.assertEqual(parts[0][0], "birds")
        self.assertTrue(all(sj == "birds" for sj, *_ in parts))

    def test_mixed_segment_subjects_stay_empty(self):
        parts = GB._plan_parts(self.plan(("birds", "flowers")))
        self.assertIsNone(parts[0][0])                                     # 推測しない(節の対象が分かれるとき)


class KamoWords(unittest.TestCase):
    def test_kanji_kamo_is_read_as_the_question_target(self):
        self.assertEqual(SA.normalize("鴨を見に行きたい")[0], "カモを見に行きたい")
        self.assertEqual(SA.normalize("鴨が見たい")[0], "カモが見たい")

    def test_place_names_and_species_kanji_are_not_rewritten(self):
        for q in ("鴨川の紅葉を見たい", "鴨居の野鳥", "真鴨を見たい", "小鴨はいつ来る?"):
            self.assertEqual(SA.normalize(q)[0], q, q)

    def test_group_kanji_is_not_a_species_writing(self):
        self.assertNotIn("鴨", SA.alias_table())                         # 写真の代表の種・カードの照合には使わない
        self.assertFalse(any("鴨" in ws for ws in SA.word_groups().values()))

    def test_subjects(self):
        pol = AP.load_policy()
        for q in ("カモを見に行きたい", "カモ類を見に行きたい", "鴨を見に行きたい", "白鳥を見に行きたい", "シギを見たい"):
            c = AR.resolve(SA.normalize(q)[0], NOW, pol, None)
            self.assertEqual(c["subjects"], ["birds"], q)


if __name__ == "__main__":
    unittest.main()
