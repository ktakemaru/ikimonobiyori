"""2026-12-16(指示書 birds-followup §1。本人の決定 8 番): カモの仲間の種で名所・カードを選ぶ。通信しない。
1. 仲間の語(カモ・カモ類・鴨)は、データにあるカモの種(マガモ・ヒドリガモ…)でも当たる(season_place.yaml の group_members)。
2. 仲間の語は前後がカタカナでないときだけ当てる(「ユリカモメ」「カモメ」の「カモ」に当てない)。
3. 「ユリカモメを見たい」「白鳥」「シギ」は今までどおり。写真の種の読み方(種の名前の表)は変えない。
名所はテストの中で作った合成の名所(実在の名所の今の様子ではない)。"""
import unittest
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_materials as GM
from ikimonobiyori import season_place as SP
from ikimonobiyori import species_alias as SA


def _guide(name, kinds):
    return {"scope": "place", "prefecture": "東京都", "municipality": "千代田区", "name": name, "theme": "野鳥",
            "approval": {"state": "approved"}, "kinds": [{"kind": k} for k in kinds],
            "sources": [{"url": "https://city.example.jp/park", "title": "試験の公園", "class": "A"}],
            "season": {"text": "冬", "window": {"start": "12-01", "end": "02-28"}}}


ENTRIES = [_guide("試験の沼(ユリカモメだけ)", ["ユリカモメ", "オオバン"]),
           _guide("試験の池(ガモの種)", ["ヒドリガモ", "キンクロハジロ"]),
           _guide("試験の公園(カモ)", ["カモ"]),
           _guide("試験の干潟(シギ)", ["ハマシギ", "シギ"]),
           _guide("試験の湖(白鳥)", ["コハクチョウ"])]
KINDS = sorted({k["kind"] for e in ENTRIES for k in e["kinds"]}, key=len, reverse=True)


def _clear_alias_caches():
    """species_alias の覚えた表(lru_cache)を消す。種の一覧を作り物にしている間に覚えた表が、あとのテスト
    (test_stage82_names など)に残らないように(2026-12-18 長時間の作業 L4)。"""
    for f in (SA._sources, SA.alias_table, SA.table_hiragana, SA.word_groups):
        f.cache_clear()


class KamoMembers(unittest.TestCase):
    def setUp(self):
        _clear_alias_caches()
        self.addCleanup(_clear_alias_caches)              # 差し替えを戻した(下の addCleanup)あとに消す
        for name, val in (("_guide_entries", ENTRIES), ("_flower_entries", []), ("_catalog_kinds", KINDS)):
            p = mock.patch.object(SP, name, return_value=list(val))
            p.start()
            self.addCleanup(p.stop)

    def spots(self, q):
        names = []
        for sp in SP.resolve_all(SA.normalize(q)[0]):
            names += [r["name"] for r in SP.gather(sp, "東京")]
        return names

    def test_kamo_picks_duck_species_not_yurikamome(self):
        for q in ("カモを見に行きたい", "カモ類を見に行きたい", "鴨を見に行きたい"):
            got = self.spots(q)
            self.assertNotIn("試験の沼(ユリカモメだけ)", got, q)       # ユリカモメだけを理由にカモの名所に入れない
            self.assertIn("試験の池(ガモの種)", got, q)                 # 「〜ガモ」の種のある名所は入る
            self.assertIn("試験の公園(カモ)", got, q)

    def test_yurikamome_unchanged(self):
        got = self.spots("ユリカモメを見たい")
        self.assertEqual(got, ["試験の沼(ユリカモメだけ)"])

    def test_shigi_and_swan_still_hit_member_species(self):
        self.assertIn("試験の干潟(シギ)", self.spots("シギを見たい"))
        self.assertIn("試験の湖(白鳥)", self.spots("白鳥を見に行きたい"))

    def test_kamo_word_needs_non_katakana_neighbors(self):
        self.assertFalse(SP.word_in("カモ", "ユリカモメ"))
        self.assertFalse(SP.word_in("カモ", "カモメ"))
        self.assertTrue(SP.word_in("カモ", "カモ類が多い"))
        self.assertTrue(SP.word_in("カモ", "冬のカモ・シギ"))
        self.assertTrue(SP.word_in("シギ", "ハマシギ"))                 # 仲間の表にない語は今までどおり

    def test_resolve_kamo_has_members(self):
        sp = SP.resolve_all("カモを見に行きたい")[0]
        self.assertEqual(sp["name"], "カモ")
        for m in ("マガモ", "ヒドリガモ", "キンクロハジロ"):
            self.assertIn(m, sp["match"])
        self.assertNotIn("ユリカモメ", sp["match"])


class CardHit(unittest.TestCase):
    def test_species_hit_uses_members_and_guard(self):
        spw = ["カモ"] + SP.group_members()["カモ"]
        self.assertFalse(GB.species_hit(spw, "三番瀬のカモメ カモメ一般"))
        self.assertFalse(GB.species_hit(spw, "手賀沼 ユリカモメ"))
        self.assertTrue(GB.species_hit(spw, "石神井公園 ヒドリガモ"))
        self.assertTrue(GB.species_hit(spw, "カモの食べ方 カモ類"))


class TownSpots(unittest.TestCase):
    """市区町村の名所の絞り込み(_subject_spots)でも、カモの種で当て、ユリカモメだけの名所は外す。"""
    def test_town_spots_use_member_species(self):
        spots = [{"name": "試験の池", "subject": "birds", "kinds": ["ヒドリガモ"]},
                 {"name": "試験の沼", "subject": "birds", "kinds": ["ユリカモメ"]},
                 {"name": "試験の川", "subject": "birds", "kinds": ["カモ類"]}]
        got = [s["name"] for s in GB._subject_spots(spots, {"question": "カモを見たい", "subjects": ["birds"]}, GB.cfg())]
        self.assertEqual(got, ["試験の池", "試験の川"])

    def test_yurikamome_town_spots_unchanged(self):
        spots = [{"name": "試験の池", "subject": "birds", "kinds": ["ヒドリガモ"]},
                 {"name": "試験の沼", "subject": "birds", "kinds": ["ユリカモメ"]}]
        got = [s["name"] for s in GB._subject_spots(spots, {"question": "ユリカモメを見たい", "subjects": ["birds"]}, GB.cfg())]
        self.assertEqual(got, ["試験の沼"])


class ThemeCardGuard(unittest.TestCase):
    def test_guard_can_be_turned_off_for_theme_cards(self):
        # 「ユリカモメを見たい」のテーマのカード(テーマの語「カモ」)は、今までどおり文字の並びで当てる(ズグロカモメのカードが残る)
        self.assertTrue(GB.species_hit(["カモ"], "ズグロカモメ一般", guard=False))
        self.assertFalse(GB.species_hit(["カモ"], "ズグロカモメ一般"))


class PhotoReadingUnchanged(unittest.TestCase):
    def test_group_word_is_not_a_photo_species(self):
        self.assertNotIn("カモ", SA.alias_table())                        # 種の名前の書き方の表(写真・カードの照合)に仲間の語を足していない
        for m in SP.group_members()["カモ"]:
            self.assertNotIn("カモ", SA.alias_table().get(m, ""))

    def test_species_match_words_of_yurikamome(self):
        self.assertNotIn("マガモ", GM.species_match_words("ユリカモメを見たい"))


if __name__ == "__main__":
    unittest.main()
