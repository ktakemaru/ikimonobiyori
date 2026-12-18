"""2026-12-19(本人の決定 4): 質問の「ノゾリキスゲ」(野反湖の当地名)を、ニッコウキスゲの質問として読む。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide


class NozoriKisugeWord(unittest.TestCase):
    def test_nozori_kisuge_is_a_nikko_kisuge_question(self):
        themes, kinds = guide.themes_for_words(["ノゾリキスゲ"], guide.load_policy())
        self.assertEqual((themes, kinds), ({"花"}, ["ニッコウキスゲ"]))


if __name__ == "__main__":
    unittest.main()
