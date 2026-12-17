"""2026-12-18 本人の決定(P8): 場所の代表写真の枠の高さに上限(スマホの幅 200px・広い画面 260px)。写真は切らずに全体を見せ、余りはぼかした同じ写真。合成データ。通信しない。"""
import re
import unittest

import helpers as H  # noqa: F401  (通信禁止)
from test_place_photo_page import Page as PageBase

from ikimonobiyori import place_photos as PP


class Css(unittest.TestCase):
    css = PP.policy()["page"]["css"]

    def test_the_height_limits_are_in_one_variable(self):
        self.assertEqual(re.findall(r"--place-photo-max-h: (\d+)px", self.css), ["260", "200"])
        self.assertIn("@media (max-width: 480px) { .place-photo { --place-photo-max-h: 200px; } }", self.css)
        self.assertIn("max-height: var(--place-photo-max-h)", self.css)

    def test_the_whole_photo_is_shown_over_a_blurred_copy(self):
        self.assertRegex(self.css, r"\.place-photo \.ph::after \{[^}]*background-size: contain")
        self.assertRegex(self.css, r"\.place-photo \.ph::before \{[^}]*filter: blur\(")

    def test_icons_are_unchanged(self):
        self.assertIn(".icons li.photo .ph { width: 4rem; height: 4rem; aspect-ratio: 1;", self.css)


class Page(PageBase):
    def test_the_page_carries_the_limit(self):
        _r, h = self.html()
        self.assertIn("--place-photo-max-h: 260px", h)
        self.assertIn('<figure class="place-photo">', h)


del PageBase

if __name__ == "__main__":
    unittest.main()
