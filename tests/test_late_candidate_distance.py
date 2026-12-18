"""2026-12-18(長時間の作業 L3。仮): 座標を写した候補(あとから足した候補)にも、その座標から距離を出す。合成データ。通信しない。
箱根美術館が「あとから足した候補」に回ると、座標があるのに距離が「未計算」になっていた。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_materials as GM

C = GB.cfg()
PT = {"lat": 35.249, "lon": 139.05}          # 箱根町あたり(合成の名所。名所の辞書には無い名前)


def row(**kw):
    return {"subject": "flowers", "name": "合成の美術館の庭", "prefecture": "神奈川県", "city": None,
            "distance_km": None, "distance_text": C["distance"]["estimated_label"], "lat": PT["lat"], "lon": PT["lon"], **kw}


class LateCandidateDistance(unittest.TestCase):
    def test_copied_coordinates_give_a_distance(self):
        rs = [row()]
        self.assertEqual(GB.fill_missing_distances(rs, None, C), 1)
        want, _label = GM.distance_text("合成の美術館の庭", None, None, prefecture="神奈川県", c=C, point=PT)
        self.assertIsNotNone(want)
        self.assertEqual(rs[0]["distance_km"], want)
        self.assertNotEqual(rs[0]["distance_text"], C["distance"]["estimated_label"])

    def test_rows_that_have_a_distance_or_no_coordinates_are_unchanged(self):
        rs = [row(distance_km=12, distance_text="直線で約12km"), row(name="座標なし", lat=None, lon=None)]
        before = [dict(r) for r in rs]
        self.assertEqual(GB.fill_missing_distances(rs, None, C), 0)
        self.assertEqual(rs, before)

    def test_birds_are_not_used(self):
        rs = [row(subject="birds")]
        self.assertEqual(GB.fill_missing_distances(rs, None, C), 0)
        self.assertIsNone(rs[0]["distance_km"])

    def test_the_name_lookup_still_comes_first(self):
        # 名所の辞書に座標がある名前は、渡した座標より辞書の座標を使う(今までどおり)
        a, _ = GM.distance_text("六義園", None, None, c=C)
        b, _ = GM.distance_text("六義園", None, None, c=C, point=PT)
        self.assertIsNotNone(a)
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
