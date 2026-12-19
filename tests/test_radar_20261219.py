"""指示書 biyori-page-unify-instructions-20261219 の 2-3: イキモノレーダー(ページの中の SVG の地図)と CSP の meta を外したこと。合成データ(通信しない)。

- 最初の文のすぐ後に置く。iframe・外のファイル・通信を使わない。スクリプトはページの中の 1 つだけ。
- マークの大きさはコンシェルの週末レーダーの生きもののマークと同じ(上の段 10・下の段 5.5)。ボタンは 全部・花・紅葉・野鳥。
- 外から来た文字(場所の名前・様子・種)はすべて escape する(名前に <script> を含む場所も文字として出る)。"""
import json
import re
import unittest

import helpers as H  # noqa: F401  (通信禁止)

import test_page_place_layout as PL
import test_page_tiers_20261219 as T
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import page_tiers as PT
from ikimonobiyori import radar as RD

EVIL = "<script>alert(1)</script>の池"


class Build(unittest.TestCase):
    def test_names_are_escaped_and_there_is_one_script(self):
        html, missing = RD.build([{"name": EVIL, "subject": "birds", "tier": "typical", "lat": 35.6, "lon": 139.8,
                                   "state": '"><img src=x onerror=alert(1)>', "species": "例年見られる種: <b>カモ</b>"},
                                  {"name": "座標の無い<i>場所</i>", "subject": "flowers", "tier": "this_year", "lat": None, "lon": None}],
                                 {"name": "東京", "lat": 35.681, "lon": 139.767})
        self.assertEqual(html.count("<script>"), 1)
        self.assertFalse("<script>alert" in html)
        self.assertTrue("&lt;script&gt;alert(1)&lt;/script&gt;の池" in html)
        self.assertFalse("<img" in html)
        self.assertFalse("<b>カモ" in html)
        self.assertEqual(missing, ["座標の無い<i>場所</i>"])
        self.assertTrue("地図に出せない場所: 座標の無い&lt;i&gt;場所&lt;/i&gt;" in html)

    def test_mark_sizes_buttons_and_no_external_loads(self):
        html, _m = RD.build([{"name": "上", "subject": "birds", "tier": "this_year", "lat": 35.6, "lon": 139.8},
                             {"name": "下", "subject": "flowers", "tier": "typical", "lat": 35.0, "lon": 139.1}])
        self.assertTrue('scale(0.833)' in html)          # 10 / 12
        self.assertTrue('scale(0.458)' in html)          # 5.5 / 12
        self.assertEqual(re.findall(r'<button type="button" data-f="([^"]+)"[^>]*>([^<]+)</button>', html),
                         [("all", "全部"), ("flowers", "花"), ("autumn_leaves", "紅葉"), ("birds", "野鳥")])
        for bad in ("<iframe", "srcdoc", " src=", "href=", "fetch(", "XMLHttpRequest", "import(", "http://", "https://"):
            self.assertFalse(bad in html.replace('xmlns="http://www.w3.org/2000/svg"', ""), bad)
        self.assertFalse("cloud" in html.lower())

    def test_no_places_no_radar(self):
        self.assertEqual(RD.build([{"name": "a", "subject": "birds", "tier": "typical", "lat": None, "lon": None}])[0], "")


class Page(T.Page):
    # 2-2 のテストはそちらのファイルで流す(ここでは場所の名前を変えているため)
    test_lower_tier_cards_badges_species_and_more_line = test_upper_tier_typical_place_has_the_badge_and_text_is_unchanged = None
    test_closed_place_reason_goes_under_the_caution_heading = test_card_size_is_one_switch = test_brief_without_tiers_keeps_the_old_page = None
    test_lower_species_photos_are_asked_with_a_photo_theme = test_upper_tier_places_also_show_at_most_4_species = None
    test_answer_naming_a_hidden_place_fails_the_page_check = None

    def save(self, **kw):
        got = super().save(**kw)
        if not kw.get("tiers", True):
            return got
        p = GB.brief_dir(self.env) / f"{PL.BID}.json"
        b = json.loads(p.read_text(encoding="utf-8"))
        pts = {"試験野鳥公園": (35.6, 139.8), "試験花の国": (35.2, 139.7), "試験園": (35.4, 139.6), "例年の森": (35.7, 139.5)}
        for r in b["candidates"]:
            if r["name"] in pts:
                r["lat"], r["lon"] = pts[r["name"]]
            if r["name"] == "例年の池":
                r["name"], r["lat"], r["lon"] = EVIL, 35.65, 139.85
        b["origin"] = "東京"
        PT.assign(b)
        p.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
        return got

    def test_radar_right_after_the_first_sentence_and_no_csp(self):
        r, html = self.make()
        self.assertTrue(r["check"]["ok"], r["check"])
        self.assertFalse("Content-Security-Policy" in html)
        main = html.split("<main>", 1)[1]
        self.assertLess(main.index('<p class="lead">'), main.index('id="ikimono-radar"'))
        self.assertLess(main.index('id="ikimono-radar"'), main.index('class="tier-head"'))
        self.assertLess(main.index('id="ikimono-radar"'), main.index("<h2>"))
        self.assertEqual(html.count("<script>"), 1)
        self.assertFalse("<iframe" in html)

    def test_marks_follow_the_tiers(self):
        _r, html = self.make()
        radar = html.split('id="ikimono-radar"', 1)[1].split("</svg>", 1)[0]
        marks = dict(re.findall(r'data-n="([^"]*)"[^>]*transform="translate\([^)]*\)"><circle r="11" fill="transparent"/><g transform="scale\(([0-9.]+)\)"', radar))
        self.assertEqual(marks["試験野鳥公園"], "0.833")                    # 上の段(今年の裏づけ)
        self.assertEqual(marks["試験園"], "0.458")                          # 答えの文の場所でも、例年の目安なら小さい
        self.assertEqual(marks["例年の森"], "0.458")                        # 下の段
        self.assertNotIn("閉まる寺", radar)

    def test_script_name_shows_as_text(self):
        _r, html = self.make()
        self.assertEqual(html.count("<script>"), 1)
        self.assertFalse("<script>alert" in html)
        self.assertTrue("&lt;script&gt;alert(1)&lt;/script&gt;の池" in html)

    def test_old_brief_has_no_radar(self):
        _r, html = self.make(tiers=False)
        self.assertFalse("ikimono-radar" in html)
        self.assertFalse("<script>" in html)


if __name__ == "__main__":
    unittest.main()
