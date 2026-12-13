"""指示書 followup §3(本人の決定 2026-12-13 の 6・8・9 番)。合成データ(通信しない)。

6 番: 写真つきページの書き方の表に、ひらがなの「つつじ」「いろはかえで」「ぶな」を足す(2 字の「ぶな」は短いひらがなの守りを通るときだけ)
8 番: 写真の事前取得の一覧に、冬の答えに出る種を足す(取得はしない)
9 番: 1 字の種名を読んでよい熟語に「梅祭り」「冬至梅」「寒紅梅」を足す(「観梅」は足さない)"""
import unittest
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

import test_page_place_layout as PL
from ikimonobiyori import guide, guide_answer_page as GAP

EXTRA = {n: {"name": n, "taxon_id": 980 + i} for i, n in enumerate(["ウメ", "ブナ", "イロハモミジ", "ヤマツツジ"])}


class Base(PL.Base):
    """写真の対応表は試験の表(test_page_place_layout)に、この試験で使う種を足したもの。"""

    def setUp(self):
        p = mock.patch.dict(PL.TABLE, EXTRA)
        p.start()
        self.addCleanup(p.stop)
        super().setUp()


def _found(env, body):
    text = "## 今回のおすすめ\n1. **試験の公園** — " + body + "\n"
    return [(n, w) for n, _t, w in GAP._found({"brief": "b-none", "text": text}, env, all_hits=True)]


class HiraganaAliases(Base):
    def found(self, body):
        return _found(self.env, body)

    def test_tsutsuji_and_irohakaede(self):
        self.assertEqual(self.found("つつじといろはかえでの紅葉です。"), [("ツツジ", "つつじ"), ("イロハモミジ", "いろはかえで")])

    def test_buna(self):
        self.assertEqual(self.found("ぶなの森が黄葉しています。"), [("ブナ", "ぶな")])

    def test_buna_not_inside_other_words(self):
        """2 字の「ぶな」は、動詞の送り仮名(「並ぶなど」「選ぶな」)の中では読まない。"""
        self.assertEqual(self.found("お店が並ぶなど、にぎやかです。"), [])
        self.assertEqual(self.found("道を選ぶなら東口から。"), [])


class UmeCompounds(Base):
    def found(self, body):
        return _found(self.env, body)

    def test_new_compounds(self):
        for w in ("梅祭り", "冬至梅", "寒紅梅"):
            self.assertEqual(self.found(w + "の季節です。"), [("ウメ", "梅")], w)

    def test_kanbai_not_added(self):
        self.assertEqual(self.found("観梅の季節です。"), [])

    def test_place_name_still_not_read(self):
        """場所の名前の中の「梅」(曽我梅林)は今までどおり読まない。"""
        self.assertEqual(self.found("曽我梅林へ行きます。"), [])


class PrefetchList(unittest.TestCase):
    def test_winter_species_in_prefetch(self):
        pf = guide.load_policy()["photos"]["prefetch"]
        for n in ("ミヤコドリ", "ヒシクイ", "ホオジロガモ", "ズグロカモメ"):
            self.assertIn(n, pf["野鳥"], n)
        self.assertIn("ニホンスイセン", pf["花"])
        self.assertIn("マンサク", pf["野草"])


if __name__ == "__main__":
    unittest.main()
