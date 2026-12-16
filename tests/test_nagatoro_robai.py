"""長瀞のロウバイの 2 つの名前(2026-12-17 の I2)。通信なし。"""
import unittest

import yaml

import nonet  # noqa: F401
from ikimonobiyori import observations as O


class NagatoroRobai(unittest.TestCase):
    def test_alias_points_to_one_name(self):
        self.assertEqual(O.place_alias_table({}).get("宝登山ロウバイ園"), "長瀞宝登山臘梅園")

    def test_catalog_uses_the_railway_window_and_keeps_the_other_source(self):
        doc = yaml.safe_load((O.DATA_FILES_DIR / "catalog" / "flowers.yaml").read_text(encoding="utf-8"))
        e = next(x for x in doc["entries"] if x["id"] == "hana-0079")
        self.assertEqual(e["name"], "長瀞宝登山臘梅園")
        w = e["flower_windows"][0]
        self.assertEqual((w["start"], w["end"]), ("01-11", "02-28"))
        self.assertIn("www.nagatoro.gr.jp", w["note"])                       # もう一方の出典は注記に残す
        self.assertNotIn("宝登山ロウバイ園", {x["name"] for x in doc["entries"]})


if __name__ == "__main__":
    unittest.main()
