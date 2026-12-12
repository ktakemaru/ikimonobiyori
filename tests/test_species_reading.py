"""指示書 species-reading(本人の決定 2026-12-12)。合成データ(通信しない)。

§2 「桜」「菊」を代表の種で読む(本文に具体的な桜の名前があれば代表は重ねない)
§4 読んでよい熟語(紅梅・藤棚など)
§5 長いカタカナの語の一部を種として拾わない(すべての経路)"""
import unittest
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

import test_page_place_layout as PL
from ikimonobiyori import answer_page as APG
from ikimonobiyori import guide_answer_page as GAP
from test_page_place_layout import places

SRC = "\n出典\n・試験の会(12/12時点、公式) https://example.org/a\n"
EXTRA = {n: {"name": n, "taxon_id": 900 + i} for i, n in enumerate(
    ["ウメ", "フジ", "ソメイヨシノ", "イエギク", "フユザクラ", "カワヅザクラ", "ライチョウ", "リンドウ", "ヒナリンドウ"])}
CANDS = {"flowers": [{"name": "試験花の国", "flower_kinds": [], "current": {}},
                     {"name": "試験桜山公園", "flower_kinds": [], "current": {}},
                     {"name": "試験曽我梅林", "flower_kinds": [], "current": {}}]}
REPS = {"サクラ": {"name": "ソメイヨシノ", "label": "ソメイヨシノ", "reason": "試験"},
        "キク": {"name": "イエギク", "label": "イエギク", "reason": "試験"}}


class Base(PL.Base):
    reps = None                                                     # None なら設定のまま

    def setUp(self):
        p = mock.patch.dict(PL.TABLE, EXTRA)
        p.start()
        self.addCleanup(p.stop)
        if self.reps is not None:
            c = APG.cfg()                                           # 設定は読むたびに新しい写しなので、写しを差し替える
            c["representatives"] = {**c["representatives"], **self.reps}
            q = mock.patch.object(APG, "cfg", return_value=c)
            q.start()
            self.addCleanup(q.stop)
        super().setUp()

    def names(self, text):
        return [n for n, _t in GAP.species_all({"brief": "b-none", "text": text}, self.env)]

    def page(self, text, cands=CANDS):
        r, html = self.make(text=text + SRC, cands=cands)
        return r, html, [x["name"] for x in r["species"]]


class GenericYields(Base):
    """§2 の仕組み: 総称の代表(サクラ)は、本文に具体的な桜の名前があれば重ねない。"""
    reps = REPS

    def test_sakura_reads_as_the_generic(self):
        self.assertEqual(self.names("桜が見頃です。"), ["サクラ"])

    def test_specific_cherry_wins(self):
        self.assertEqual(self.names("冬桜が見頃です。"), ["フユザクラ"])
        self.assertEqual(self.names("冬桜が見頃です。春の桜は3月です。"), ["フユザクラ"])   # 代表は重ねない

    def test_yield_in_place_blocks(self):
        text = ("今週末のおすすめです。\n\n## 花\n\n"
                "- **試験花の国**(直線で約28km) — 冬桜が見頃です。\n"
                "- **試験寺**(直線で約18km) — 春は桜の名所です。\n")
        r, html, names = self.page(text)
        self.assertIn("フユザクラ", names)
        self.assertNotIn("サクラ", names)
        self.assertTrue(r["check"]["ok"], r["check"])


class SakuraKikuRepresentatives(Base):
    """§2 の代表の種(仮。設定のまま): 桜 → ソメイヨシノ、菊 → イエギク。写真には「写真は○○」。"""

    def test_sakura_gets_the_someiyoshino_photo_with_the_caption(self):
        r, html, names = self.page("今週末は試験の庭で桜が見頃です。\n")
        self.assertEqual(names, ["サクラ"])
        self.assertIn('aria-label="サクラ"', html)
        self.assertIn(APG.cfg()["representative_caption"].format(label="ソメイヨシノ"), html)
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_specific_cherry_photo_and_no_representative(self):
        r, html, names = self.page("今週末は試験の庭で冬桜が見頃です。\n")
        self.assertEqual(names, ["フユザクラ"])
        self.assertNotIn("写真はソメイヨシノ", html)

    def test_place_name_alone_gives_no_cherry(self):
        text = ("今週末のおすすめです。\n\n## 花\n\n"
                "- **試験桜山公園**(直線で約90km) — 冬の花が見られます。\n"
                "- **試験寺**(直線で約18km) — イチョウが見頃でした。\n")
        r, html, names = self.page(text)
        self.assertNotIn("サクラ", names)
        self.assertNotIn("写真はソメイヨシノ", html)

    def test_kiku(self):
        for text in ("試験の庭で菊まつりが開かれています。", "試験の庭で菊が見頃です。"):
            self.assertEqual(self.names(text), ["キク"], text)
        r, html, names = self.page("試験の庭で菊まつりが開かれています。\n")
        self.assertIn('aria-label="キク"', html)
        self.assertIn("写真はイエギク(栽培の菊)", html)

    def test_hiragana_named_cherries_are_not_the_representative(self):
        """§2 の補足: 「あたみ桜」「しだれ桜」は具体的な桜の名前。ソメイヨシノの写真を付けず、ほかの「桜」の代表も重ねない。"""
        for text in ("熱海であたみ桜が咲き始めました。", "しだれ桜が見頃です。", "あたみ桜が見頃です。春の桜は3月です。"):
            self.assertNotIn("サクラ", self.names(text), text)

    def test_wild_aster_is_not_kiku(self):
        self.assertEqual(self.names("道ばたに野菊が咲いています。"), [])   # 前後が漢字の字は読まない(野菊はキクではない)


def note(text, start, end, shown=True):
    return {"season": {"text": text, "window": {"start": start, "end": end}, "shown": shown}}


class StartOnlySeason(unittest.TestCase):
    """§3-1(本人の決定 B): 始まりだけの時期(「〜ごろから渡来」「〜に渡ってくる」)は、12 月に「時期の外」と決めず「時期は未確認」。"""

    def setUp(self):
        from ikimonobiyori import guide_page
        self.state = guide_page.season_state

    def test_start_only_is_unknown_in_december(self):
        self.assertEqual(self.state(note("10月下旬ごろから渡来", "10-21", "10-31"), 12), "unknown")
        self.assertEqual(self.state(note("10〜11月に関東平野へ渡ってくる冬鳥", "10-01", "11-30"), 12), "unknown")
        self.assertEqual(self.state(note("例年11月ごろから", "11-01", "11-30"), 1), "unknown")

    def test_start_only_still_now_inside_its_window(self):
        self.assertEqual(self.state(note("10月下旬ごろから渡来", "10-21", "10-31"), 10), "now")

    def test_fixed_end_month_is_in_season_in_december(self):
        self.assertEqual(self.state(note("10月下旬ごろから渡来", "10-21", "03-31"), 12), "now")

    def test_full_periods_unchanged(self):
        self.assertEqual(self.state(note("11月から12月", "11-01", "12-31"), 1), "out")                 # 始まりと終わりがある
        self.assertEqual(self.state(note("秋から冬に飛来し、春に戻る", "09-01", "05-31"), 7), "out")    # 戻る時期がある
        self.assertEqual(self.state(note("10月に飛来。関東の低地では11月中旬〜12月に普通", "10-01", "12-31"), 2), "out")
        self.assertEqual(self.state(note("春と秋の渡り(秋は9月ごろ)", "09-01", "09-30"), 12), "out")  # 旅鳥(始まりだけの文ではない)
        self.assertEqual(self.state(note("10月下旬ごろから渡来", "10-21", "10-31", shown=False), 12), "unknown")


class SeasonDataFixed(unittest.TestCase):
    """§3-2: 同じ区分の出どころに終わりまで書いた時期があれば、始まりだけの時期より先に使う(記録にある月だけ。月を足さない)。"""

    def test_full_period_source_is_used_first(self):
        import test_stage23 as S23
        from ikimonobiyori import guide, guide_page
        k = {"scope": "kind", "theme": "冬鳥", "name": "試験の鳥", "kinds": ["試験の鳥"]}
        rows = S23.recs({**k, "url": "https://www.pref.mie.lg.jp/a", "season": {"text": "10月下旬ごろから渡来", "from": "10月下旬", "to": "10月下旬"}},
                        {**k, "url": "https://www.pref.niigata.lg.jp/b", "season": {"text": "冬鳥(渡来・越冬)", "from": "10月", "to": "4月"}})
        e = S23.build(rows)["試験の鳥"]
        self.assertEqual(e["season"]["text"], "冬鳥(渡来・越冬)")
        self.assertEqual(e["season"]["window"], {"start": "10-01", "end": "04-30"})
        self.assertTrue(e["season"]["shown"])
        self.assertEqual(guide_page.season_state(e, 12), "now")

    def test_committed_catalog(self):
        """手元のカタログ(作り直したもの): ジョウビタキ・シロハラは 12 月に「見られる時期」。もともと終わりまで書かれた種は変わらない。"""
        from ikimonobiyori import guide, guide_page
        kinds = {e["name"]: e for e in guide.committed_entries(catalog_only=True) if e.get("scope") == "kind"}
        for n in ("ジョウビタキ", "シロハラ", "ツグミ"):
            self.assertEqual(guide_page.season_state(kinds[n], 12), "now", n)
        self.assertEqual(kinds["ツグミ"]["season"]["window"], {"start": "10-01", "end": "12-31"})
        self.assertEqual(kinds["カモ類"]["season"]["window"], {"start": "09-01", "end": "05-31"})
        self.assertEqual(guide_page.season_state(kinds["シギ・チドリ類"], 12), "out")


class Compounds(Base):
    """§4(本人の決定 C): 読んでよい熟語(紅梅・白梅・梅林・藤棚)。場所の名前・梅雨・青梅・藤沢市は読まない。"""

    def test_listed_compounds_are_read(self):
        self.assertEqual(self.names("試験の庭で紅梅が咲き始めました。"), ["ウメ"])
        self.assertEqual(self.names("試験の庭で白梅が咲いています。"), ["ウメ"])
        self.assertEqual(self.names("試験の庭の梅林を歩けます。"), ["ウメ"])
        self.assertEqual(self.names("試験の庭の藤棚が見頃です。"), ["フジ"])

    def test_place_names_win(self):
        self.assertEqual(self.names("曽我梅林へ出かけます。"), [])
        self.assertEqual(self.names("湯河原梅林へ出かけます。"), [])
        r, html, names = self.page("今週末は試験曽我梅林へ出かけます。\n")
        self.assertNotIn("ウメ", names)

    def test_other_kanji_words_stay_unread(self):
        for text in ("梅雨の晴れ間です。", "青梅の山です。", "藤沢市の公園です。"):
            self.assertEqual(self.names(text), [], text)

    def test_list_file_shape(self):
        lines = (GAP._compounds())
        for w in ("紅梅", "白梅", "梅林", "藤棚"):
            self.assertIn(w, lines)
        for w in ("梅雨", "青梅", "藤沢"):
            self.assertFalse(any(w in x for x in lines), w)


class KatakanaInside(Base):
    """§5(本人の決定 D): 長いカタカナの語の一部は、どの経路(今までの形・場所ごと・総合ページ・公開の前の確かめ)でも種として読まない。"""

    def test_shared_rule(self):
        self.assertFalse(GAP.kata_ok("ライチョウ", 1, 5))
        self.assertFalse(GAP.kata_ok("ヒナリンドウ", 2, 6))
        self.assertTrue(GAP.kata_ok("イチョウ並木", 0, 4))
        self.assertTrue(GAP.kata_ok("リンドウが咲く", 0, 4))
        self.assertFalse(GAP.kata_in("イチョウ", "ライチョウがいます"))
        self.assertTrue(GAP.kata_in("イチョウ", "ライチョウとイチョウ"))

    def test_classic_path(self):
        self.assertEqual(self.names("山でライチョウを見ました。"), ["ライチョウ"])
        self.assertEqual(self.names("高原でヒナリンドウが咲いていました。"), ["ヒナリンドウ"])
        self.assertEqual(self.names("イチョウが見頃です。"), ["イチョウ"])
        self.assertEqual(self.names("イチョウ並木を歩きます。"), ["イチョウ"])
        self.assertEqual(self.names("リンドウが咲く草原です。"), ["リンドウ"])

    def test_generic_katakana_inside_longer_names(self):
        for text in ("サクラタデが咲いています。", "キクイタダキがいました。", "キクイモの花です。"):
            got = self.names(text)
            self.assertNotIn("サクラ", got, text)
            self.assertNotIn("キク", got, text)

    def test_place_blocks(self):
        text = ("今週末のおすすめです。\n\n## 山\n\n"
                "- **試験花の国**(直線で約28km) — ライチョウとヒナリンドウが見られます。\n"
                "- **試験寺**(直線で約18km) — イチョウ並木とリンドウが見頃です。\n")
        r, html, names = self.page(text)
        self.assertEqual(sorted(names), sorted(["ライチョウ", "ヒナリンドウ", "イチョウ", "リンドウ"]))
        got = places(html)
        self.assertNotIn("イチョウ", got.get("試験花の国", []))
        self.assertNotIn("リンドウ", got.get("試験花の国", []))
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_place_blocks_without_the_real_word(self):
        text = ("今週末のおすすめです。\n\n## 山\n\n"
                "- **試験花の国**(直線で約28km) — ライチョウとヒナリンドウが見られます。\n"
                "- **試験寺**(直線で約18km) — 冬の花が見られます。\n")
        r, html, names = self.page(text)
        self.assertNotIn("イチョウ", names)
        self.assertNotIn("リンドウ", names)

    def test_check_page_does_not_count_inside_words(self):
        """公開の前の確かめ: 「ライチョウ」だけの節にイチョウの写真があれば、名前の出ない写真として止める。"""
        card = '<li class="photo"><div class="ph ph1" role="img" aria-label="イチョウ"></div></li>'
        html = f'<html><body><h1>題</h1><h2>山</h2><p>ライチョウを見ました。</p><ul>{card}</ul></body></html>'
        ok = GAP.check_page(html.replace("ライチョウ", "イチョウ"), {"sections": False, "words": {"イチョウ": ["イチョウ"]}, "derived": {}, "allowed_urls": []})
        self.assertTrue(ok["ok"], ok)
        got = GAP.check_page(html, {"sections": False, "words": {"イチョウ": ["イチョウ"]}, "derived": {}, "allowed_urls": []})
        self.assertFalse(got["ok"], got)


if __name__ == "__main__":
    unittest.main()
