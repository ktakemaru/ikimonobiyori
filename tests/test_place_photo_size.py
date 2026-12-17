"""2026-12-18 本人の決定(P8): 場所の代表写真は枠ごと小さくする。枠の幅の上限は広い画面 360px・画面の幅 480px 以下 280px(見本 梅_案A_幅360)。
枠は 3:2 のまま左寄せ。横長の写真は枠いっぱい、縦長の写真だけ枠の中でぼかしを敷いて全体を見せる(photo_pool の決まり)。合成データ。通信しない。"""
import re
import unittest

import helpers as H  # noqa: F401  (通信禁止)
from test_place_photo_page import Page as PageBase

from ikimonobiyori import place_photos as PP


class Css(unittest.TestCase):
    css = PP.policy()["page"]["css"]

    def test_the_width_limits_are_in_one_variable(self):
        self.assertEqual(re.findall(r"--place-photo-max-w: (\d+)px", self.css), ["360", "280"])
        self.assertIn("@media (max-width: 480px) { .place-photo { --place-photo-max-w: 280px; } }", self.css)
        self.assertIn("max-width: var(--place-photo-max-w)", self.css)

    def test_no_height_limit_and_no_blur_for_every_photo(self):
        self.assertNotIn("max-height", self.css)
        self.assertNotIn("blur", self.css)                          # ぼかしは photo_pool の縦長の写真の決まりだけ
        self.assertIn(".place-photo .ph { aspect-ratio: 3 / 2; }", self.css)

    def test_icons_are_unchanged(self):
        self.assertIn(".icons li.photo .ph { width: 4rem; height: 4rem; aspect-ratio: 1;", self.css)


class Page(PageBase):
    def test_the_page_carries_the_limit(self):
        _r, h = self.html()
        self.assertIn("--place-photo-max-w: 360px", h)
        self.assertIn('<figure class="place-photo">', h)


del PageBase

if __name__ == "__main__":
    unittest.main()
