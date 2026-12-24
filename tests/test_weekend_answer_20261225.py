"""指示書 biyori-auto-instructions-20261225 の第1部: 週末のおすすめが「控えの答え」になった件の直し。通信しない。合成データ・一時フォルダだけ。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import answer_gates as AG, answer_plan as AP, answer_run as AR
from ikimonobiyori import ask_verify as V, official_pages as OP, skeleton as SK
from test_stage63a import facts_doc, spot, subj

NL = "\n"
NOTE = "同じ園内でも満開の場所と遅咲きの場所があり、そろって咲くわけではない"


def note_spot(date=None, **kw):
    return spot("試験の岬", 20, state="見頃前", subject="flowers", city="岬市",
                notices=[{"text": NOTE, "date": date, "url": "https://hana.example.org/cape", "publisher": "試験市"}], **kw)


class NoticeWords(unittest.TestCase):
    """1-1: 記録の注意書きの中の状態の語を、今の状態と読まない。"""

    def setUp(self):
        self.f = facts_doc({"flowers": subj("flowers", note_spot(), spot("試験の丘", 40, subject="flowers", city="丘町"))})
        self.plan = AP.build(self.f, "flowers")
        self.text = SK.compose(self.f, self.plan)
        self.line = next(l for l in self.text.splitlines() if NOTE in l)

    def codes(self, text):
        return [e["detail"] for e in AR.gate_check(text, self.f, self.plan, ())["errors"] if e["code"] == "unknown_state"]

    def test_the_recorded_notice_line_passes(self):
        self.assertEqual(self.codes(self.text), [])

    def bad_pick(self):
        return NL.join(l + "満開です。" if l.startswith(("①", "②")) and "試験の岬" in l else l for l in self.text.splitlines()) + NL

    def test_a_pick_line_with_an_unrecorded_state_still_stops(self):
        self.assertIn("満開", self.codes(self.bad_pick()))

    def test_a_notice_line_with_an_added_state_still_stops(self):
        bad = self.text.replace(self.line, self.line + "今は落葉です。")
        self.assertIn("落葉", self.codes(bad))
        self.assertIn("満開", self.codes(self.text.replace(self.line, "試験の岬: いまは満開の場所がある(公式のお知らせ)")))

    def test_an_error_only_in_the_notices_drops_the_line_not_the_place(self):
        bad = self.text.replace(self.line, "試験の岬: いまは満開の場所がある(公式のお知らせ)")
        g = AR.gate_check(bad, self.f, self.plan, ())
        self.assertFalse(g["ok"])
        got = AR.partial_answer(self.f, self.plan, g, [], False, ())
        self.assertEqual(got["removed"], [])
        self.assertIn("① ", got["text"])
        self.assertIn("試験の岬", got["text"])
        self.assertNotIn("満開", got["text"])
        self.assertNotIn(AP.load_policy()["skeleton"]["before_heading"], got["text"])      # 中身のない見出しを残さない

    def test_an_error_in_a_pick_line_still_drops_the_place(self):
        got = AR.partial_answer(self.f, self.plan, AR.gate_check(self.bad_pick(), self.f, self.plan, ()), [], False, ())
        self.assertEqual(got["removed"], ["試験の岬"])

    def test_a_safety_error_in_the_notices_is_still_by_place(self):
        i = self.text.splitlines().index(self.line)
        loc = AG.localize([{"code": "x", "gate": "safety", "detail": "", "line": i}], self.text, self.plan)
        self.assertIn("試験の岬", loc["by_candidate"])

    def test_the_form_with_and_without_a_date(self):
        self.assertTrue(self.line.endswith("(公式のお知らせ)"))
        self.assertNotIn("(時点の", self.text)
        self.assertTrue(OP.notice_lines([note_spot("2026-11-07")])[0]["line"].endswith("(11/7時点の公式のお知らせ)"))

    def test_an_undated_notice_with_a_festival_word_is_not_a_mix(self):
        c = spot("試験の花園", subject="flowers", festivals=[{"name": "菊まつり", "url": "https://hana.example.org/f", "period_line": "主催者が設定した期間: まつり期間中(11/1〜11/30)"}])
        f = facts_doc({"flowers": subj("flowers", c)})
        head = "① 試験の花園: 今の状況は見頃(11/7時点、試験市)。例年の見頃: 11月。" + NL + NL
        codes = lambda t: [e["code"] for e in V.check(t, f)["answer_errors"]]  # noqa: E731
        self.assertNotIn("festival_mixed_with_state", codes(head + "試験の花園: まつり期間中は開園時点から混みます(公式のお知らせ)" + NL))
        self.assertIn("festival_mixed_with_state", codes(head + "試験の花園: まつり期間中は開園時点から混みます" + NL))


if __name__ == "__main__":
    unittest.main()
