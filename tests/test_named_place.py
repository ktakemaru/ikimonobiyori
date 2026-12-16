"""名所の名前を挙げた質問を、名指しの場所として読む(2026-12-16 の指示書 5-4。仮置き)。通信しない。一時のデータ置き場にだけ書く。"""
import unittest
from datetime import timedelta

import helpers as H  # noqa: F401  (通信禁止)
from test_cand_subject import NOW, _Env

from ikimonobiyori import current_status as CS
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_verify as GV
from ikimonobiyori import observations as O

Q = "井の頭公園で今の時期に見られる鳥は?"


class Names(unittest.TestCase):
    def names(self, q):
        with _Env():
            return [x["name"] for x in GB.named_places(q)]

    def test_name_alias_and_short_form(self):
        for q, want in ((Q, "井の頭恩賜公園"), ("井の頭恩賜公園の鳥", "井の頭恩賜公園"), ("今週末井の頭公園で鳥を見たい", "井の頭恩賜公園"),
                        ("今週末、昭和記念公園に行きたい", "国営昭和記念公園"), ("新宿御苑の紅葉は今どう?", "新宿御苑")):
            self.assertEqual(self.names(q), [want], q)

    def test_first_half_of_the_name(self):
        """2026-12-17(I5。仮置き): 名所の表の名前の前半だけの呼び方。2 つ以上に当たるもの・地域の名前は当てない。"""
        self.assertEqual(self.names("葛西臨海公園で今見られる鳥は?"), ["葛西臨海公園 鳥類園"])
        self.assertEqual(self.names("羊山公園の花は今どう?"), ["羊山公園 芝桜の丘"])
        for q in ("城山公園の花は?", "軽井沢の紅葉", "河口湖の紅葉", "葛西臨海公園駅の近くの鳥"):
            self.assertEqual(self.names(q), [], q)

    def test_not_a_named_place(self):
        for q in ("今週末のおすすめ", "野鳥のおすすめ", "白鳥を見に行きたい", "箱根の紅葉", "長瀞の紅葉", "高尾山の紅葉", "芝公園駅の近くの紅葉",
                  "新宿御苑から行ける紅葉"):
            self.assertEqual(self.names(q), [], q)

    def test_two_places_in_order(self):
        self.assertEqual(self.names("三溪園と新宿御苑の紅葉"), ["三溪園", "新宿御苑"])


class Briefs(unittest.TestCase):
    def test_no_this_year_information(self):
        with _Env():
            d = GB.build(Q, now=NOW)
            GB.save(d)
            md = GB.render_md(d)
            p = d["asked_place"][0]
            self.assertEqual((p["name"], p["word"], p["this_year"]), ("井の頭恩賜公園", "井の頭公園", False))
            self.assertLess(md.index("## 聞かれた場所"), md.index("## 候補と順位"))
            self.assertIn("この場所の今年の情報はありません", md)
            self.assertNotIn("open", d["current_status"])
            self.assertEqual([(t["kind"], t["where"]) for t in d["research"]["targets"] if t["kind"] in ("open_breadth", "current_status")],
                             [("current_status", "井の頭恩賜公園")])
            CS.note_searched(d["id"], "井の頭恩賜公園", found=False, reason="試験", now=NOW + timedelta(minutes=5))
            text = "井の頭恩賜公園の、この場所の今年の情報はありません。\n\n## 注意\n\n- 鳥を驚かせないよう、離れて静かに見てください。\n\n[場所]\n記録: 井の頭恩賜公園\n知識: なし\n"
            codes = {e["code"] for e in GV.check(text, d)["errors"]}
        self.assertFalse(codes & {"current_research_skipped", "open_known_unused", "too_few_candidates"}, codes)

    def test_this_year_record_comes_first(self):
        rec = {"subject": "birds", "name": "井の頭恩賜公園", "prefecture": "東京都", "city": "武蔵野市", "kind": "カモ", "state": "池にカモの仲間が来ています",
               "state_date": "2026-12-14", "url": "https://www.kensetsu.metro.tokyo.lg.jp/test", "publisher": "試験の運営者(作り物)", "source_class": "official"}
        with _Env():
            O.record([rec], now=NOW - timedelta(hours=1))
            d = GB.build(Q, now=NOW)
            md = GB.render_md(d)
        p = d["asked_place"][0]
        self.assertTrue(p["candidates"][0]["facts"])
        head = md[md.index("## 聞かれた場所"): md.index("## 候補と順位")]
        self.assertIn("池にカモの仲間が来ています", head)

    def test_place_outside_the_ranking_is_added(self):
        with _Env():
            d = GB.build("さむかわ冬のひまわりの花は今どう?", now=NOW)
            names = [r["name"] for r in d["candidates"]]
            self.assertTrue(any(n.startswith("さむかわ冬のひまわり") for n in names), names)

    def test_open_question_has_no_asked_place(self):
        with _Env():
            d = GB.build("今週末のおすすめ", now=NOW)
        self.assertNotIn("asked_place", d)
        self.assertIn("open", d["current_status"])


if __name__ == "__main__":
    unittest.main()
