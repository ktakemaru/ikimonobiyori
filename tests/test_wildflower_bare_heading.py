"""指示書 page-layout-finish §3(本人の決定 2026-12-12): 野草のページの見出し「写真が取れなかった花・写真を出さない花」を
「写真のない花」に言い換える(中身の花の説明のカードは変えない)。高山植物のページの同じ見出しと、山麓の野草の
「写真を出していない野草」も同じ言い方(「写真のない野草」)にそろえた。通信しない。"""
import re
import unittest
from datetime import datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide, wildflower as W, wildflower_page as P

NOW = datetime(2026, 11, 3, 12, 0, tzinfo=timezone(timedelta(hours=9)))
JPEG = (b"\xff\xd8\xff" + b"0" * 50)
OLD = ("写真が取れなかった花", "写真を出さない花", "写真を出していない")


def only_komakusa(name):
    if name == "コマクサ":
        return ({"image_type": "jpeg", "attribution": "(c) 試験, some rights reserved", "license": "CC-BY", "photo_page": "https://www.inaturalist.org/photos/1"}, JPEG)
    return None


class BareHeading(unittest.TestCase):
    def setUp(self):
        self.p = guide.load_policy()

    def test_site_page(self):
        r = W.query(site="m041", month=7, with_photo=False)
        html = P.build(r, policy=self.p, now=NOW, photo_for=only_komakusa)
        self.assertIn("<h2>写真のない花</h2>", html)
        for w in OLD:
            self.assertNotIn(w, html)
        bare = html.split("<h2>写真のない花</h2>", 1)[1].split("<h2>", 1)[0]
        self.assertIn("ハクサンイチゲ", bare)                               # 中身(花の説明のカード)はそのまま
        self.assertIn('<li class="card"><h3>', bare)

    def test_overview_pages(self):
        for month, focus in ((7, None), (7, "alpine"), (5, None)):
            r = W.overview(month=month)
            if focus:
                r["focus"] = focus
            html = P.build_overview(r, policy=self.p, now=NOW, photo_for=only_komakusa)
            for w in OLD:
                self.assertNotIn(w, html, (month, focus))
            heads = re.findall(r"<h2>(.*?)</h2>", html)
            self.assertIn("写真のない花", heads, (month, focus))
            for h in heads:
                if "写真" in h:
                    self.assertIn(h, ("写真のない花", "写真のない野草"))

    def test_policy_words(self):
        w = self.p["wildflower"]["page"] if "wildflower" in self.p else None
        if w is None:
            w = next(v["page"] for v in self.p.values() if isinstance(v, dict) and isinstance(v.get("page"), dict) and "heading_bare" in v["page"])
        self.assertEqual(w["heading_bare"], "写真のない花")
        self.assertEqual(w["heading_lowland_bare"], "写真のない野草")


if __name__ == "__main__":
    unittest.main()
