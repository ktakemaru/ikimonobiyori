"""2026-12-18: 吾妻山公園(二宮町)の代表点。本人が地図で示した菜の花畑(山西1093)を、国土地理院の住所検索で座標にした。通信しない。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import catalog as CM


class AzumayamaPoint(unittest.TestCase):
    def test_point_is_the_nanohana_field(self):
        e = next(x for x in CM.load_catalog("flowers")["entries"] if x["name"] == "吾妻山公園")
        self.assertEqual((e["point"]["lat"], e["point"]["lon"]), (35.30, 139.25))
        self.assertIn("国土地理院 住所検索", e["point"]["source"])
        self.assertIn("本人が地図で示した", e["point"]["source"])
        self.assertEqual(e["location_precision"], "area_1km")


if __name__ == "__main__":
    unittest.main()
