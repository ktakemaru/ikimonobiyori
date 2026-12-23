"""地名の中の漢字 1 字(「藤沢」の藤・「桜木町」の桜)を花の名前として読まない(2026-12-23。本人の承認)。通信しない。"""
import unittest

import helpers  # noqa: F401  (通信禁止)

from ikimonobiyori import answer_run as AR
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_materials as GM
from ikimonobiyori import season_place as SP
from ikimonobiyori import species_alias as SA


def names(q):
    return [x["name"] for x in SP.resolve_all(q)]


class PlaceNames(unittest.TestCase):
    def test_flower_char_in_a_place_name_is_not_a_species(self):
        for q in ("藤沢から行ける紅葉の名所は?", "藤沢市の紅葉は?", "藤枝市の紅葉は?", "桜木町から行ける紅葉の名所は?", "桜井市の紅葉は?", "梅田から行ける紅葉は?",
                  "青梅市の紅葉は?", "菊名から行ける紅葉の名所は?", "蓮田市の紅葉は?"):
            self.assertEqual(names(q), [], q)
            self.assertEqual(SA.species_in(q), [], q)
            self.assertEqual(GM.species_match_words(q), [], q)
            self.assertEqual(AR.resolve_topics(q), (["autumn_leaves"], None, False), q)

    def test_birds_question_stays_birds(self):
        self.assertEqual(AR.resolve_topics("藤沢市で野鳥を見るなら?")[0], ["birds"])

    def test_flower_question_from_the_town_keeps_flowers(self):
        q = "藤沢から行ける花の名所は?"
        self.assertEqual(names(q), [])
        self.assertEqual(AR.resolve_topics(q)[0], ["flowers"])

    def test_species_after_a_place_name_is_still_read(self):
        for q, want in (("藤沢駅から行ける藤の名所は?", ["藤"]), ("桜木町の桜は?", ["桜"]), ("青梅の梅の見頃は?", ["梅"]), ("藤岡市の冬桜は?", ["冬桜"])):
            self.assertEqual(names(q), want, q)

    def test_flower_words_are_unchanged(self):
        for q, want in (("藤の名所は?", ["藤"]), ("藤棚の名所は?", ["藤"]), ("桜並木の名所", ["桜"]), ("梅園の見頃", ["梅"]), ("菊の名所", ["菊"]), ("蓮田の見頃は?", ["蓮"])):
            self.assertEqual(names(q), want, q)

    def test_card_question_and_themes_keep_the_place_name(self):
        self.assertEqual(GB._card_question("桜木町の桜は?"), "桜木町のサクラは?")
        self.assertNotIn("桜", GB._theme_words("桜木町の紅葉は?", ["autumn_leaves"], GB.cfg()))


if __name__ == "__main__":
    unittest.main()
