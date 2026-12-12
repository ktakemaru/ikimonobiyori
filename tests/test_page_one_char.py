"""指示書 page-layout-finish §2(本人の決定 2026-12-12「1 字の種名は読む。場所の名前の中の字は除く」)。合成データ(通信しない)。

写真の種を選ぶときだけ、書き方の表の漢字 1 字の書き方(梅・椿・藤など)を種として読む。
- 場所の名前(答えの場所の箇条・名所カタログ・資料の候補・施設の台帳)の中の字は数えない(「桜山公園」の桜、「熱海梅園」の梅)
- 前か後ろの字が漢字なら読まない(「梅雨」「青梅」「藤沢」「椿山荘」「野菊」)
- 当たる種が写真の対応表・総称の代表に無い語(「菊」)は読まない
- 同じ種の写真は最初の場所だけ(今までどおり)"""
import unittest
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

import test_page_place_layout as PL
from ikimonobiyori import guide_answer_page as GAP
from test_page_place_layout import places

SRC = "\n出典\n・試験の会(12/12時点、公式) https://example.org/a\n"
EXTRA = {"ウメ": {"name": "ウメ", "taxon_id": 901}, "フジ": {"name": "フジ", "taxon_id": 902},
         "ソメイヨシノ": {"name": "ソメイヨシノ", "taxon_id": 903}}
CANDS = {"flowers": [{"name": "試験花の国", "flower_kinds": ["ウメ"], "current": {"kind": "ウメ", "state": "見頃"}},
                     {"name": "熱海試験梅園", "flower_kinds": ["ウメ"], "current": {"kind": "ウメ", "state": "見頃"}},
                     {"name": "試験桜山公園", "flower_kinds": ["フユザクラ"], "current": {}}]}


class Base(PL.Base):
    def setUp(self):
        p = mock.patch.dict(PL.TABLE, EXTRA)
        p.start()
        self.addCleanup(p.stop)
        super().setUp()

    def page(self, text, cands=CANDS):
        r, html = self.make(text=text + SRC, cands=cands)
        return r, html, [x["name"] for x in r["species"]]


class OneCharSpecies(Base):

    def test_ume_in_the_text_gets_the_ume_photo(self):
        r, html, names = self.page("今週末は試験の庭で梅が見頃です。\n")
        self.assertIn("ウメ", names)
        self.assertIn('aria-label="ウメ"', html)
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_ume_in_a_place_block(self):
        text = ("今週末のおすすめです。\n\n## おすすめ\n\n"
                "- **試験花の国**(直線で約28km) — 12月11日時点で、梅が見頃です。\n"
                "- **試験寺**(直線で約18km) — 12月3日時点では、イチョウが見頃でした。\n")
        r, html, _n = self.page(text)
        got = places(html)
        self.assertEqual(got["試験花の国"], ["ウメ"])
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_place_names_alone_give_no_photo(self):
        """「桜山公園」「熱海梅園」の名前だけがあり、本文に種としての「桜」「梅」が無い答え。"""
        text = ("今週末のおすすめです。\n\n## おすすめ\n\n"
                "- **熱海試験梅園**(直線で約70km) — 12月11日時点で、まだ咲いていません。\n"
                "- **試験桜山公園**(直線で約90km) — 冬の花が見られます。\n"
                "- **試験寺**(直線で約18km) — 12月3日時点では、イチョウが見頃でした。\n")
        r, html, names = self.page(text)
        for n in ("ウメ", "ソメイヨシノ", "フユザクラ"):
            self.assertNotIn(n, names)
            self.assertNotIn(f'aria-label="{n}"', html)
        self.assertEqual(places(html)["熱海試験梅園"], [])                   # 場所の名前からも拾わない
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_place_names_alone_in_the_classic_layout(self):
        r, html, names = self.page("熱海試験梅園と試験桜山公園へ行ってきました。\n")
        self.assertNotIn("ウメ", names)
        self.assertEqual(GAP.species_all({"brief": PL.BID, "text": "熱海試験梅園と試験桜山公園へ行ってきました。"}, self.env), [])

    def test_unknown_place_name_with_a_kanji_neighbor_is_not_read(self):
        """カタログに無い名前でも、前後が漢字の字は読まない(「梅園」「梅雨」「青梅」「藤沢」)。"""
        text = "別の梅園は梅雨のころ閉まり、青梅の丘陵や藤沢市にも足をのばせます。\n"
        self.assertEqual(GAP.species_all({"brief": "b-none", "text": text}, self.env), [])

    def test_same_species_only_at_the_first_place(self):
        text = ("今週末のおすすめです。\n\n## おすすめ\n\n"
                "- **試験花の国**(直線で約28km) — 梅が見頃です。\n"
                "- **熱海試験梅園**(直線で約70km) — こちらも梅が咲き始めました。\n")
        r, html, _n = self.page(text)
        got = places(html)
        self.assertEqual(got["試験花の国"], ["ウメ"])
        self.assertEqual(got["熱海試験梅園"], [])
        self.assertEqual(html.count('aria-label="ウメ"'), 1)
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_one_char_word_without_a_photo_species_is_not_read(self):
        """当たる種が写真の対応表にも総称の代表にも無い 1 字の語は読まない(この試験の表には「ハス」が無いので「蓮」)。
        2026-12-12(指示書 species-reading §2。本人の決定 A): 「菊」「桜」は総称の代表(イエギク・ソメイヨシノ)ができたので読む。"""
        words = GAP._one_char_words(self.env)
        self.assertIn("梅", words)
        self.assertNotIn("蓮", words)
        self.assertEqual(GAP.species_all({"brief": "b-none", "text": "蓮が見頃です。"}, self.env), [])
        self.assertIn("菊", words)
        self.assertIn("桜", words)

    def test_longer_words_still_win(self):
        """「寒椿」「蝋梅」の中の字は 1 字の種として数えない(長い語から)。"""
        got = [n for n, _t in GAP.species_all({"brief": "b-none", "text": "寒椿と蝋梅が咲いています。"}, self.env)]
        self.assertNotIn("ウメ", got)
        self.assertNotIn("ツバキ", got)

    def test_sections_page_reads_ume(self):
        text = ("はじめの文。\n\n## 花\n試験の庭で梅が咲いています。\n\n## 野鳥\n試験干潟でカワセミが見られます。\n")
        doc = {"brief": PL.BID, "text": text + SRC}
        self.save(text=text + SRC, cands={**CANDS, "birds": [{"name": "試験干潟"}]})   # 総合ページは資料の対象が 2 つ以上
        plan = GAP.section_plan(doc, self.env)
        self.assertIsNotNone(plan)
        by = {s["heading"]: [x["name"] for x in s["species"]] for s in plan["sections"]}
        self.assertEqual(by["花"], ["ウメ"])
        self.assertIn("梅", plan["words"]["ウメ"])

    def test_min_word_chars_is_unchanged(self):
        self.assertEqual(GAP.cfg()["min_word_chars"], 2)                     # 1 字を何でも読む形にしない(題・場所の名前の隠し方は今までどおり)


if __name__ == "__main__":
    unittest.main()
