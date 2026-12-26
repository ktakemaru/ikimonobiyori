"""指示書 page-layout-followup(本人の決定 2026-12-12): 写真つきページの並びの続き。合成データ(通信しない)。

§2 縦長の写真は切らずに全体を見せ、ぼかした背景を敷く(test_photo_fit.py にも)
§3 総合ページ(紅葉・花・野鳥の見出しが 2 つ以上)も場所ごとのブロックにする。同じ場所は 1 回だけ。本文に出ない種には写真を付けない
§4 今までの形のページでも、本文に出ない記録の種の写真を出さない
§5 鳥だけのページ・計画のページの作業メモ(写真が取れなかった鳥/花)はページに出さず、標準エラーと作業の記録(omitted)へ"""
import io
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_answer_page as GAP
from test_page_place_layout import Base as PlaceBase
from test_page_place_layout import places
from test_weekend_page_sections import TEXT as SEC_TEXT
from test_weekend_page_sections import Base as SecBase
from test_weekend_page_sections import sections


def between(html, a, b):
    i = html.index(a)
    return html[i: html.index(b, i)]


class SectionsPageIsPlaceBlocks(SecBase):
    """§3: 総合ページも、紅葉・花・野鳥の見出しの下に場所ごとのブロック(場所名・補足・状況の文・その場所の写真)を並べる。"""

    def test_place_blocks_under_the_subject_headings(self):
        r, html = self.make()
        got = places(html)
        self.assertEqual(list(got), ["試験の庭園", "試験寺", "試験公園", "試験干潟"])
        self.assertEqual(got["試験寺"], ["イロハモミジ", "イチョウ"])        # 写真はその場所のブロックの中
        self.assertEqual(got["試験公園"], ["サザンカ"])
        self.assertEqual(got["試験干潟"], [])                               # 本文に鳥の名前が無い: 記録の鳥を足さない
        self.assertIn('<section class="place">', between(html, "<h2>紅葉</h2>", "<h2>花</h2>"))
        self.assertIn("試験公園", between(html, "<h2>花</h2>", "<h2>野鳥</h2>"))
        self.assertIn('<p class="lead">', html.split("<h2>")[0])           # 導入文は題のすぐ下
        self.assertTrue(r["check"]["ok"], r["check"])
        self.assertTrue(r["species"])

    def test_no_photo_for_species_not_in_the_text(self):
        _r, html = self.make()
        for n in ("ハシビロガモ", "カワセミ", "キク"):
            self.assertNotIn(f'aria-label="{n}"', html)
        self.assertNotIn("本文に種の名前は出ていません", html)

    def test_substitute_note_stays_in_the_block_of_the_center(self):
        _r, html = self.make()
        note = GAP.sec_cfg()["substitute_note"].format(shown="サザンカ", center="カリアンドラ")
        block = next(m.group(1) for m in re.finditer(r'<section class="place">(.*?)</section>', html, re.S) if "試験公園" in m.group(1))
        self.assertIn(note, block)
        self.assertEqual(html.count(note), 1)

    def test_substitute_note_names_only_the_photos_of_its_block(self):
        """2026-12-26: 節のほかの場所の写真の種を、その場所の写真のように並べない。"""
        text = SEC_TEXT.replace("## 花\n", "## 花\n- **試験干潟**: キクが咲いています。\n").replace("カリアンドラが開花中です。", "カリアンドラが開花中です。カリアンドラは赤い花です。")
        _r, html = self.make(text=text)
        self.assertIn('aria-label="キク"', html)
        notes = re.findall(r"写真は[^<]*の写真は取れませんでした[^<]*", html)
        self.assertEqual(notes, [GAP.sec_cfg()["substitute_note"].format(shown="サザンカ", center="カリアンドラ")])

    def test_same_place_under_two_headings_is_one_block(self):
        text = SEC_TEXT.replace("## 花\n", "## 花\n- **試験の庭園**(直線で約6km): 茶室の前でサザンカが咲いています。\n")
        r, html = self.make(text=text)
        self.assertEqual(len(re.findall(r"<h3>試験の庭園</h3>", html)), 1)   # 同じ場所を 2 回出さない
        block = places(html)
        self.assertIn("サザンカ", block["試験の庭園"])                     # 写真も最初のブロックにまとめる
        first = between(html, "<h3>試験の庭園</h3>", "</section>")
        self.assertIn("12月3日時点で見ごろです", first)
        self.assertIn("茶室の前でサザンカが咲いています", first)           # 2 回目の文も落とさない(文は変えない)
        self.assertNotIn("試験の庭園", between(html, "<h2>花</h2>", "<h2>野鳥</h2>").replace("試験公園", ""))
        self.assertEqual(html.count('aria-label="サザンカ"'), 1)
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_species_named_outside_the_places_go_to_the_end_of_the_section(self):
        text = SEC_TEXT.replace("## 注意\n", "- 過去5年の観察記録では、カワセミの記録が多くなっています。\n\n## 注意\n")
        r, html = self.make(text=text)
        bird = between(html, "<h2>野鳥</h2>", "<h2>注意</h2>")
        self.assertIn('aria-label="カワセミ"', bird)
        self.assertNotIn("カワセミ", places(html)["試験干潟"])             # 場所のブロックの外(項目の最後)
        self.assertLess(bird.index("カワセミの記録が多く"), bird.index('aria-label="カワセミ"'))
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_center_shown_under_an_earlier_heading_needs_no_note(self):
        """同じ種は最初の場所だけに載る。後の項目の中心の種の写真が前の項目にあるときは、言い換えの文なしで確かめに通る。"""
        text = SEC_TEXT.replace("温室でカリアンドラが開花中です。門の付近のサザンカも開花中でした。",
                                "もみじの下でサザンカが咲き、もみじの葉も残っています。もみじが見事です。")
        r, html = self.make(text=text)
        self.assertEqual(html.count('aria-label="イロハモミジ"'), 1)
        self.assertNotIn("の写真は取れませんでした", html)               # 写真はあるので「取れませんでした」と書かない
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_photo_moved_into_another_place_is_caught(self):
        r, html = self.make()
        card = re.search(r'<li class="photo"><div class="ph ph\d+" role="img" aria-label="サザンカ">.*?</li>', html, re.S).group(0)
        moved = html.replace(card, "").replace("<h3>試験干潟</h3>", "<h3>試験干潟</h3>" + '<ul class="photos">' + card + "</ul>", 1)
        info = {"sections": True, "places": True, "words": {"サザンカ": ["サザンカ"]}, "derived": {}, "allowed_urls": None, "centers": {}}
        self.assertIn("photo_outside", [e["code"] for e in GAP.check_page(moved, info)["errors"]])

    def test_sections_page_without_place_items_keeps_the_section_layout(self):
        text = ("はじめの文。\n\n## 紅葉\n試験寺ではもみじが見頃です。\n\n## 花\n試験公園でサザンカが咲いています。\n\n"
                "## 野鳥\n試験干潟には冬鳥が来ています。\n\n出典\n・試験の会 https://example.org/garden\n")
        r, html = self.make(text=text, cited=("F001",))
        self.assertNotIn('<section class="place">', html)
        got = sections(html)
        self.assertEqual(got["紅葉"], ["イロハモミジ"])
        self.assertEqual(got["花"], ["サザンカ"])
        self.assertEqual(got["野鳥"], [])                                  # 記録の鳥は足さない
        self.assertTrue(r["check"]["ok"], r["check"])



class ClassicPageAddsNoRecordSpecies(PlaceBase):
    """§4: 場所の箇条が無い答え・どの場所にも種が出ない答え(今までの形)でも、本文に出ない記録の種(コスモスなど)・代表の木の写真を出さない。"""

    def test_record_flower_kind_not_in_the_text_is_not_shown(self):
        text = "試験花の国では、つばき園でツバキが咲いています。\n\n出典\n・試験の会(12/12時点、公式) https://example.org/a\n"
        r, html = self.make(text=text)
        self.assertNotIn('<section class="place">', html)                  # 今までの形
        self.assertIn('aria-label="ツバキ"', html)
        self.assertNotIn("コスモス", html)                                  # 試験花の国の記録の花の種類
        self.assertNotIn("コスモス", [x["name"] for x in r["species"]])

    def test_record_birds_of_a_named_park_are_not_shown(self):
        text = "試験野鳥公園では冬鳥が見られます。\n\n出典\n・試験の会(12/12時点、公式) https://example.org/a\n"
        r, html = self.make(text=text)
        self.assertEqual(r["species"], [])                                 # 写真が 0 枚でもよい(関係のない写真を出さない)
        self.assertNotIn('aria-label="', html)

    def test_no_representative_trees_for_autumn_answers(self):
        text = "試験寺の紅葉が見頃です。\n\n出典\n・試験の会(12/12時点、公式) https://example.org/a\n"
        r, html = self.make(text=text)
        self.assertNotIn("イロハモミジ", html)
        self.assertNotIn("イチョウ", html)
        self.assertEqual(GAP.species_all({"brief": "b-none", "text": text}, self.env), [])



class WorkNotesLeaveTheOtherPages(unittest.TestCase):
    """§5: 鳥だけのページ・計画のページ・公園の鳥のページにも「写真が取れなかった鳥/花/種」の行を出さない。
    標準エラーと作業の記録(logs/last_guide_page.json の omitted_by_page)に出す。答えのページの記録は変えない。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}
        p = mock.patch.dict(os.environ, self.env)
        p.start()
        self.addCleanup(p.stop)
        rec = GAP.last_page_path(self.env)                                 # 先に作った答えのページの記録(公開前のフックが読む)
        rec.parent.mkdir(parents=True, exist_ok=True)
        rec.write_text(json.dumps({"saved_at": "2026-10-30T09:00:00+09:00", "brief": "b-x", "sha256": "abc", "omitted": {"no_photo": ["ツバキ"]}}), encoding="utf-8")

    def record(self):
        return json.loads(GAP.last_page_path(self.env).read_text(encoding="utf-8"))

    def test_bird_page_command(self):
        from ikimonobiyori import guide
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = guide.main(["page", "--theme", "野鳥", "--date", "2026-10-30", "--no-ensure-photos"])
        self.assertEqual(rc, 0)
        page = Path(out.getvalue().strip()).read_text(encoding="utf-8")
        self.assertNotIn("写真が取れなかった", page)
        self.assertIn("写真が取れなかった鳥: ", err.getvalue())            # 写真のキャッシュが空なので、どの鳥も写真なし
        d = self.record()
        got = d["omitted_by_page"]["guide_page:野鳥"]
        self.assertTrue(got["omitted"]["no_photo"])
        self.assertTrue(got["path"].endswith(".html"))
        self.assertEqual((d["sha256"], d["brief"], d["omitted"]), ("abc", "b-x", {"no_photo": ["ツバキ"]}))   # 答えのページの記録はそのまま

    def test_plan_page(self):
        from datetime import datetime, timedelta, timezone
        from ikimonobiyori import ask
        from test_stage57 import facts_doc, flower_subject, koyo_subject
        f = ask.Flow(Path(self.tmp.name) / "work", now=datetime(2026, 11, 7, 12, 0, tzinfo=timezone(timedelta(hours=9))), env=self.env)
        f._save("facts.json", facts_doc({"autumn_leaves": koyo_subject(), "flowers": flower_subject()}))
        f.plan()
        doc = f.page()
        html = Path(doc["path"]).read_text(encoding="utf-8")
        self.assertNotIn("写真が取れなかった", html)
        self.assertTrue(doc["omitted"]["no_photo"])                         # 写真のキャッシュが空
        self.assertTrue(doc["notes"][0].startswith("写真が取れなかった種: "))
        self.assertEqual(self.record()["omitted_by_page"]["plan_page"]["omitted"], doc["omitted"])
        self.assertEqual(self.record()["sha256"], "abc")



class KantsubakiByScientificName(unittest.TestCase):
    """§6: カンツバキを、学名で Wikimedia Commons を探す対象に足した(段階52 の形。ライセンスの範囲は今までどおり)。"""

    def test_in_the_scientific_names(self):
        from ikimonobiyori import guide
        ph = guide.load_policy()["photos"]
        self.assertEqual(ph["scientific_names"]["value"]["カンツバキ"], "Camellia hiemalis")
        pats = ph["commons"]["license_patterns"]
        self.assertFalse(any(re.fullmatch(p, "CC BY-NC 4.0") for p in pats))   # 非営利限定は使わない

    def test_tachikantsubaki_has_no_alias_of_its_own(self):
        """「立寒椿」は今の別名「寒椿」を含むのでカンツバキとして読まれる。独自の別名は足していない(決めてほしいことに回した)。"""
        from ikimonobiyori import season_place as SP
        self.assertNotIn("立寒椿", SP.cfg()["guide_page"].get("aliases") or {})


if __name__ == "__main__":
    unittest.main()
