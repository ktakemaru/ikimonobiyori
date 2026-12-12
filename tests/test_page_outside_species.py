"""指示書 page-layout-outside-species(本人の決定 2026-12-12): 場所ごとのブロックで作るページ(総合ページでないもの)でも、
場所の文の外(導入文・知識のひとこと・節の説明の文)にだけ名前の出る種は、その種の名前が出た節の最後に写真を置く。
導入文にだけ出る種は最初の節の最後(見出しが無ければページの最後)。場所のブロックに出た種は重ねない。合成データ(通信しない)。"""
import re
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_answer_page as GAP
from test_page_place_layout import Base, places

SRC = "\n出典\n・試験の会(12/12時点、公式) https://example.org/a\n"


def between(html, a, b):
    i = html.index(a)
    j = html.find(b, i)
    return html[i: j if j >= 0 else len(html)]


def outside_places(html):
    return re.sub(r'<section class="place">.*?</section>', "", html, flags=re.S)


class OutsideSpecies(Base):

    def page(self, text):
        r, html = self.make(text=text + SRC)
        return r, html

    def test_species_named_outside_the_places_go_to_the_end_of_the_section(self):
        text = ("今週末のおすすめです。\n\n## 水辺\n\n"
                "- **試験野鳥公園**(直線で約22km) — マガモが見られます。\n\n"
                "近くの川では試験鳥01も見られます。\n\n"
                "## これから\n\n"
                "- **試験寺**(直線で約18km) — イチョウが色づき始めました。\n")
        r, html = self.page(text)
        sec = between(html, "<h2>水辺</h2>", "<h2>これから</h2>")
        self.assertIn('aria-label="試験鳥01"', outside_places(sec))                      # 節の最後(場所のブロックの外)
        self.assertLess(sec.index("試験鳥01も見られます"), sec.index('aria-label="試験鳥01"'))
        self.assertNotIn("試験鳥01", [n for v in places(html).values() for n in v])
        self.assertEqual(places(html)["試験野鳥公園"], ["マガモ"])
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_intro_only_species_goes_to_the_end_of_the_first_section(self):
        text = ("今週末は試験鳥02と試験鳥03がおすすめです。\n\n## 水辺\n\n"
                "- **試験野鳥公園**(直線で約22km) — マガモが見られます。\n\n"
                "## これから\n\n"
                "- **試験寺**(直線で約18km) — イチョウが色づき始めました。\n\n"
                "春には試験鳥03も渡ってきます。\n")
        r, html = self.page(text)
        first = outside_places(between(html, "<h2>水辺</h2>", "<h2>これから</h2>"))
        second = outside_places(between(html, "<h2>これから</h2>", "</body>"))
        self.assertIn('aria-label="試験鳥02"', first)                                    # 導入文だけ: 最初の節の最後
        self.assertNotIn('aria-label="試験鳥03"', first)                                 # 導入文と「これから」に出る: 最初に出る節の最後
        self.assertIn('aria-label="試験鳥03"', second)
        self.assertNotIn('aria-label="試験鳥0', html.split("<h2>")[0])                   # 導入文の横には置かない
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_intro_only_species_without_headings_goes_to_the_end_of_the_page(self):
        text = ("今週末は試験鳥02がおすすめです。\n\n"
                "- **試験野鳥公園**(直線で約22km) — マガモが見られます。\n")
        r, html = self.page(text)
        self.assertIn('aria-label="試験鳥02"', outside_places(html))
        self.assertLess(html.index("</section>"), html.index('aria-label="試験鳥02"'))
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_species_already_in_a_place_block_is_not_repeated(self):
        text = ("今週末はマガモがおすすめです。\n\n## 水辺\n\n"
                "- **試験野鳥公園**(直線で約22km) — マガモが見られます。\n\n"
                "マガモは冬鳥です。\n")
        r, html = self.page(text)
        self.assertEqual(html.count('aria-label="マガモ"'), 1)
        self.assertEqual(places(html)["試験野鳥公園"], ["マガモ"])
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_unread_and_unrelated_words_get_no_photo(self):
        """「注意」の読めなかった情報源の文(冬桜)と、もっと長いカタカナの語の一部(ライチョウの中のイチョウ)は数えない。
        本文に名前の無い種(名所の記録のコスモス)も足さない(今までどおり)。"""
        r, html = self.make()
        for n in ("フユザクラ", "コスモス"):
            self.assertNotIn(f'aria-label="{n}"', html)
        text = ("山ではライチョウを探しましょう。\n\n## 水辺\n\n"
                "- **試験野鳥公園**(直線で約22km) — マガモが見られます。\n")
        r, html = self.page(text)
        self.assertNotIn('aria-label="イチョウ"', html)

    def test_the_limits_count_the_section_end_photos(self):
        """上限は今のまま: 節の最後の写真も 1 つの組として場所ごとの上限(8)に、全体の上限(20)に数える。場所の 1 枚は残る。"""
        secs = "".join(f"## 節{j}\n\n" + "・".join(f"試験鳥{k:02d}" for k in range(1 + 9 * j, 10 + 9 * j)) + "も見られます。\n\n" for j in range(3))
        text = ("今週末のおすすめです。\n\n## 水辺\n\n"
                "- **試験野鳥公園**(直線で約22km) — マガモが見られます。\n\n" + secs)
        r, html = self.page(text)
        per, total = (GAP._limit(GAP.place_cfg()[k]) for k in ("max_per_place", "max_total"))
        self.assertEqual(len(re.findall(r'role="img"', html)), total)
        for j in range(3):
            sec = between(html, f"<h2>節{j}</h2>", "<h2>" if j < 2 else "</main>")
            self.assertLessEqual(len(re.findall(r'role="img"', sec)), per)
        self.assertIn('aria-label="マガモ"', html)
        self.assertTrue(r["omitted"]["over_limit"])
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_photo_of_a_section_species_moved_to_another_section_is_caught(self):
        text = ("今週末のおすすめです。\n\n## 水辺\n\n"
                "- **試験野鳥公園**(直線で約22km) — マガモが見られます。\n\n"
                "近くの川では試験鳥01も見られます。\n\n"
                "## これから\n\n"
                "- **試験寺**(直線で約18km) — イチョウが色づき始めました。\n")
        r, html = self.page(text)
        card = re.search(r'<ul class="photos"><li class="photo"><div class="ph ph\d+" role="img" aria-label="試験鳥01">.*?</ul>', html, re.S).group(0)
        moved = html.replace(card, "").replace("<h2>これから</h2>", "<h2>これから</h2>" + card, 1)
        info = {"sections": False, "places": True, "words": r_words(r, html), "derived": {}, "allowed_urls": None, "centers": {}}
        self.assertIn("photo_outside", [e["code"] for e in GAP.check_page(moved, info)["errors"]])


def r_words(r, html):
    return {x["name"]: [x["name"]] for x in r["species"]}


if __name__ == "__main__":
    unittest.main()
