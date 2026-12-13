"""指示書 ume-places §5(本人の決定 4 番 2026-12-14): ざる菊のページ(神奈川県)の窓に発行元を書き、
県のホストの台帳の最初の行の名前(パークレンジャー紅葉記録)にしない。手元のカタログ(通信しない)。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import catalog as CM
from ikimonobiyori import observations as O
from ikimonobiyori import season_place as SP


class ZarugikuPublisher(unittest.TestCase):
    def setUp(self):
        self.e = next(e for e in CM.load_catalog("flowers")["entries"] if e["id"] == "hana-0023")

    def test_typical_window_publisher(self):
        tw = O._typical_from_catalog(self.e)
        self.assertEqual([t["publisher"] for t in tw], ["神奈川県"])

    def test_season_place_row_publisher(self):
        w = self.e["flower_windows"][0]
        rows = {}
        SP._catalog_row(rows, "k", dict(self.e, _subject="flowers"), self.e["tags"], 60, False, w, ["菊"], SP.cfg()["text"]["thirds"],
                        __import__("ikimonobiyori.publisher", fromlist=["x"]))
        self.assertEqual(rows["k"]["publisher"], "神奈川県")
        self.assertNotIn("パークレンジャー", rows["k"]["publisher"])


if __name__ == "__main__":
    unittest.main()
