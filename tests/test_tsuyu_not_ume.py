"""「梅雨」の梅を花の名前として読まない(2026-12-24。本人の依頼)。通信しない。"""
import unittest

import helpers  # noqa: F401  (通信禁止)

from ikimonobiyori import answer_run as AR
from ikimonobiyori import guide_materials as GM
from ikimonobiyori import season_place as SP
from ikimonobiyori import species_alias as SA


def names(q):
    return [x["name"] for x in SP.resolve_all(q)]


class Tsuyu(unittest.TestCase):
    def test_rainy_season_is_not_ume(self):
        for q in ("梅雨の花のおすすめは?", "梅雨に見られる花は?", "梅雨入り前の花の名所は?", "梅雨明けの花は?", "入梅のころの花は?"):
            self.assertEqual(names(q), [], q)
            self.assertEqual(SA.species_in(q), [], q)
            self.assertEqual(GM.species_match_words(q), [], q)
            self.assertEqual(AR.resolve_topics(q)[0], ["flowers"], q)

    def test_birds_question_stays_birds(self):
        self.assertEqual(AR.resolve_topics("梅雨に見られる野鳥は?")[0], ["birds"])

    def test_species_outside_the_word_is_still_read(self):
        for q, want in (("梅雨の前に梅の実を見たい", ["梅"]), ("梅の名所は?", ["梅"]), ("梅園の見頃は?", ["梅"]), ("梅林のおすすめは?", ["梅"])):
            self.assertEqual(names(q), want, q)
        self.assertEqual(names("梅雨のあじさいの名所は?"), names("あじさいの名所は?"))


if __name__ == "__main__":
    unittest.main()
