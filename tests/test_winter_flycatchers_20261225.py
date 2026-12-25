"""指示書 biyori-auto-instructions-20261225 の第8部: 冬のヒタキ(名所カタログに無い鳥の質問・同じ場所の距離)。通信しない。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB, season_place as SP


class BirdsWithoutPlaces(unittest.TestCase):
    def names(self, q, c=None):
        return [x["name"] for x in SP.resolve_all(q, c)]

    def test_a_bird_that_is_not_in_the_catalog_is_read_as_a_species(self):
        self.assertNotIn("ルリビタキ", SP._catalog_kinds())
        self.assertEqual(self.names("今週末、ルリビタキを見たい"), ["ルリビタキ"])
        self.assertTrue(SP.is_species_dated("今週末、ルリビタキを見たい"))
        self.assertEqual(GB._birds_without_places("今週末、ルリビタキを見たい"), ["ルリビタキ"])

    def test_open_questions_and_other_words_are_not_changed(self):
        for q in ("今週末の野鳥のおすすめ", "今週末のおすすめは?", "ウソでしょ、今週末は雨?", "キジも鳴かずば", "今週末、ヒタキの仲間を見たい"):
            with self.subTest(q=q):
                self.assertEqual(self.names(q), [])
                self.assertFalse(SP.is_species_dated(q))

    def test_a_longer_katakana_word_is_not_cut(self):
        self.assertEqual(SP._known_birds("オオルリビタキモドキ"), [])

    def test_the_catalog_words_come_first(self):
        self.assertEqual(self.names("今週末、ジョウビタキを見たい"), ["ジョウビタキ"])
        self.assertEqual(self.names("今週末、桜を見たい"), ["桜"])

    def test_it_can_be_switched_off(self):
        c = {k: v for k, v in SP.cfg().items() if k != "known_birds"}
        self.assertEqual(self.names("今週末、ルリビタキを見たい", c), [])


class SameDistance(unittest.TestCase):
    def test_the_reading_list_uses_the_distance_of_the_same_candidate(self):
        targets = [{"kind": "open_breadth", "read_first": [{"name": "試験の遊水地", "km": 2}, {"name": "試験の遊水地公園", "km": 40}, {"name": "別の池", "km": 7}]},
                   {"what": "ルリビタキ"}]
        GB._same_distance(targets, [{"name": "試験の遊水地", "distance_km": 15}, {"name": "別の池", "distance_km": None}])
        self.assertEqual([x["km"] for x in targets[0]["read_first"]], [15, 40, 7])

    def test_nothing_happens_without_candidates(self):
        targets = [{"read_first": [{"name": "試験の遊水地", "km": 2}]}]
        GB._same_distance(targets, None)
        GB._same_distance(None, [])
        self.assertEqual(targets[0]["read_first"][0]["km"], 2)


if __name__ == "__main__":
    unittest.main()
