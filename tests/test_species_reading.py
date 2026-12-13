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

    def test_group_names_are_not_the_representative(self):
        """「サクラ類」「キク科」は仲間の総称なので、代表の 1 種(ソメイヨシノ・イエギク)として読まない。「サクラが咲く」は読む。"""
        for text in ("5月中下旬にはサクラ類が咲きます。", "キク科の花が咲いています。", "サクラ属の木です。"):
            got = self.names(text)
            self.assertNotIn("サクラ", got, text)
            self.assertNotIn("キク", got, text)
        self.assertEqual(self.names("サクラが咲いています。"), ["サクラ"])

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

    def test_arrival_with_only_the_common_months_is_unknown_outside(self):
        """「10月に飛来。…11月中旬〜12月に普通」は多い時期で、去る時期ではない。2 月は「時期の外」と決めない。"""
        self.assertEqual(self.state(note("10月に飛来。関東の低地では11月中旬〜12月に普通", "10-01", "12-31"), 2), "unknown")
        self.assertEqual(self.state(note("10月に飛来。関東の低地では11月中旬〜12月に普通", "10-01", "12-31"), 12), "now")

    def test_second_period_is_unknown_outside(self):
        """春と秋の渡り・二度咲きは、窓が 1 つしかないので、もう 1 つの時期を「時期の外」と決めない。"""
        self.assertEqual(self.state(note("春と秋の渡り(秋は9月ごろ)", "09-01", "09-30"), 4), "unknown")
        self.assertEqual(self.state(note("秋〜冬(10月下旬〜12月)に咲き、春にも咲く二度咲き", "10-21", "12-31"), 4), "unknown")

    def test_start_only_still_now_inside_its_window(self):
        self.assertEqual(self.state(note("10月下旬ごろから渡来", "10-21", "10-31"), 10), "now")

    def test_fixed_end_month_is_in_season_in_december(self):
        self.assertEqual(self.state(note("10月下旬ごろから渡来", "10-21", "03-31"), 12), "now")

    def test_full_periods_unchanged(self):
        self.assertEqual(self.state(note("11月から12月", "11-01", "12-31"), 1), "out")                 # 始まりと終わりがある
        self.assertEqual(self.state(note("秋から冬に飛来し、春に戻る", "09-01", "05-31"), 7), "out")    # 戻る時期がある
        self.assertEqual(self.state(note("冬鳥(平地から林に渡来・越冬)", "10-01", "04-30"), 7), "out")    # 越冬の時期まで書いてある
        self.assertEqual(self.state(note("10月下旬ごろから渡来", "10-21", "10-31", shown=False), 12), "unknown")


class SeasonDataFixed(unittest.TestCase):
    """§3-2: 同じ区分の出どころに終わりまで書いた時期があれば、始まりだけの時期より先に使う(記録にある月だけ。月を足さない)。"""

    def test_full_period_that_does_not_overlap_is_not_used(self):
        """始まりだけの時期(10〜11月)と重ならない時期(12〜2月)には差し替えない(10〜11月を「時期の外」にしない)。"""
        import test_stage23 as S23
        k = {"scope": "kind", "theme": "冬鳥", "name": "試験の鳥", "kinds": ["試験の鳥"]}
        rows = S23.recs({**k, "url": "https://www.city.chiba.jp/a", "season": {"text": "10〜11月に関東平野へ渡ってくる冬鳥", "from": "10月", "to": "11月"}},
                        {**k, "url": "https://www.city.meguro.tokyo.jp/b", "season": {"text": "冬の鳥", "from": "12月", "to": "2月"}})
        e = S23.build(rows)["試験の鳥"]
        self.assertEqual(e["season"]["text"], "10〜11月に関東平野へ渡ってくる冬鳥")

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
        """手元のカタログ(作り直したもの)の 12 か月: 指示書の 5 種は、出典の期間の外でなければ「時期の外」にしない。ほかの種は変わらない。"""
        from ikimonobiyori import guide, guide_page
        kinds = {e["name"]: e for e in guide.committed_entries(catalog_only=True) if e.get("scope") == "kind"}

        def months(n):
            return "".join({"now": "o", "out": "x", "unknown": "?"}[guide_page.season_state(kinds[n], m)] for m in range(1, 13))
        self.assertEqual(months("ジョウビタキ"), "oooo" + "xxxxx" + "ooo")   # 新潟県「冬鳥(平地から林に渡来・越冬)」10〜4月
        # 2026-12-13(指示書 shirohara-family §3。本人の決定 3 番): TAKAO 599 MUSEUM「11月～3月頃」を記録したので 11〜3 月が「いま」
        # (以前の期待値 "?" * 9 + "oo?" は千葉市の 10〜11 月だけのときのもの。本人の決定によるデータの変更に合わせた)
        # 2026-12-13(指示書 followup §1。本人の決定 2 番): 千葉市の「10〜11月に渡ってくる」にかかる 10 月は「時期は未確認」
        # (以前の期待値 "ooo" + "x" * 7 + "oo" は、ほかの出典の時期にかかる月を「時期の外」にしていたときのもの)
        self.assertEqual(months("シロハラ"), "ooo" + "x" * 6 + "?" + "oo")
        self.assertEqual(months("ツグミ"), "?" * 9 + "ooo")
        self.assertEqual(months("シギ・チドリ類"), "?" * 8 + "o???")
        # 2026-12-13(指示書 followup §2。本人の決定 5 番): 藤岡市「冬桜は11〜12月と4月の二度咲く」を窓 2 つで記録したので、
        # 11・12・4 月が「いま」、10 月は tabi-mag などの「10月下旬〜」にかかるので「時期は未確認」、ほかは「時期の外」
        # (以前の期待値 "?" * 9 + "ooo" は、窓が 1 つで「春にも咲く」の月が分からなかったときのもの)
        # 2026-12-14(指示書 window-ume §1。本人の決定 7 番): 窓ごとに出どころを数えるので、4 月の窓は藤岡市 1 件だけで「時期は未確認」
        # (以前の期待値 "xxxo" + "x" * 5 + "?" + "oo" は、秋の窓の出どころで 4 月の窓も表示していたときのもの)
        self.assertEqual(months("冬桜(フユザクラ)"), "xxx?" + "x" * 5 + "?" + "oo")
        self.assertEqual(months("カモ類"), "ooooo" + "xxx" + "oooo")
        self.assertEqual(months("サザンカ"), "x" * 10 + "oo")
        self.assertEqual(months("ユリカモメ"), "oo" + "x" * 9 + "o")


class ShiroharaSeason(unittest.TestCase):
    """指示書 shirohara-family §3(本人の決定 2026-12-13): シロハラの例年の時期は TAKAO 599 MUSEUM の「11月～3月頃」。
    千葉市の「10〜11月に関東平野へ渡ってくる」は渡ってくる時期の記録として残す。"""

    def setUp(self):
        from ikimonobiyori import guide, guide_page
        self.gp = guide_page
        self.e = {e["name"]: e for e in guide.committed_entries(catalog_only=True) if e.get("scope") == "kind"}["シロハラ"]

    def test_now_in_winter(self):
        for m in (12, 1, 3):
            self.assertEqual(self.gp.season_state(self.e, m), "now", m)

    def test_not_in_june(self):
        self.assertNotEqual(self.gp.season_state(self.e, 6), "now")

    def test_source_and_arrival_record_kept(self):
        self.assertEqual(self.e["season"]["window"], {"start": "11-01", "end": "03-31"})
        self.assertIn("takao599museum.jp", self.e["season"]["from_url"])
        self.assertIn("10〜11月に関東平野へ渡ってくる冬鳥", self.e["season"]["other_texts"])
        self.assertTrue(any(s.get("publisher") == "TAKAO 599 MUSEUM" and s.get("class") == "A" for s in self.e["sources"]))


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


class GroupNames(Base):
    """指示書 shirohara-family §2(本人の決定 2026-12-13): 種の名前のあとに「科」「類」「属」「の仲間」が続く形は、
    仲間の総称なので、その種(代表の 1 種を含む)として読まない。1 か所の決まり(group_ok)で、すべての経路で見分ける。"""
    reps = {"ツツジ": {"name": "ヤマツツジ", "label": "ヤマツツジ", "reason": "試験"},
            "バラ": {"name": "ノイバラ", "label": "ノイバラ", "reason": "試験"}}

    def setUp(self):
        p = mock.patch.dict(PL.TABLE, {n: {"name": n, "taxon_id": 950 + i} for i, n in enumerate(["ヤマツツジ", "ノイバラ", "カモ"])})
        p.start()
        self.addCleanup(p.stop)
        super().setUp()

    def test_shared_rule(self):
        self.assertFalse(GAP.group_ok("ツツジ科の植物", 3, "ツツジ"))
        self.assertFalse(GAP.group_ok("カモ類が多い", 2, "カモ"))
        self.assertFalse(GAP.group_ok("ツツジの仲間", 3, "ツツジ"))
        self.assertFalse(GAP.group_ok("サクラ属", 3, "サクラ"))
        self.assertTrue(GAP.group_ok("ツツジが見頃", 3, "ツツジ"))
        self.assertTrue(GAP.group_ok("ツツジ", 3, "ツツジ"))
        self.assertFalse(GAP.kata_ok("バラ科の花", 0, 2))

    def test_family_names_give_no_representative(self):
        for text in ("ツツジ科の植物が見られます。", "バラ科の花が咲いています。", "ツツジの仲間が咲きます。", "バラ属の野生種です。"):
            got = self.names(text)
            self.assertNotIn("ツツジ", got, text)
            self.assertNotIn("バラ", got, text)

    def test_plain_names_still_give_the_representative(self):
        self.assertEqual(self.names("ツツジが見頃です。"), ["ツツジ"])
        self.assertEqual(self.names("バラが咲いた。"), ["バラ"])
        r, html, names = self.page("試験の庭でツツジが見頃です。\n")
        self.assertIn("写真はヤマツツジ", html)

    def test_sakura_kiku_groups_still_not_read(self):
        for text in ("5月中下旬にはサクラ類が咲きます。", "キク科の花が咲いています。", "サクラ属の木です。"):
            got = self.names(text)
            self.assertNotIn("サクラ", got, text)
            self.assertNotIn("キク", got, text)

    def test_birds_group_keeps_named_species(self):
        """「カモ類」のカモは読まない。本文に別に出る種(マガモ)の写真は残る。"""
        self.assertEqual(self.names("池にはカモ類が多く来ています。"), [])
        self.assertEqual(self.names("マガモなどのカモ類が多く来ています。"), ["マガモ"])
        self.assertEqual(self.names("カモが泳いでいます。"), ["カモ"])

    def test_one_char_group(self):
        self.assertNotIn("ウメ", self.names("庭の梅の仲間を集めた区画です。"))
        self.assertEqual(self.names("庭の梅が見頃です。"), ["ウメ"])

    def test_place_blocks(self):
        text = ("今週末のおすすめです。\n\n## 花\n\n"
                "- **試験花の国**(直線で約28km) — ツツジ科の植物が多い庭です。\n"
                "- **試験寺**(直線で約18km) — バラが見頃です。\n")
        r, html, names = self.page(text)
        self.assertNotIn("ツツジ", names)
        self.assertIn("バラ", names)
        self.assertTrue(r["check"]["ok"], r["check"])


if __name__ == "__main__":
    unittest.main()
