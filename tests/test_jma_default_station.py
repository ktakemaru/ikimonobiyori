"""2026-12-15(本人の決定。12/15 の報告 9章 8番): 気象庁の平年値の地点。通信しない(手元の観測の表だけ)。
A. 出発地が観測地点の名前でないとき(大宮・座標など)の地点は東京(既定の出発地の東京駅に合わせる。以前は横浜)。
B. 場所を言わないときの 2 地点(東京・横浜)はそのまま。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import jma_normals as JN

POL = JN.policy()


class DefaultStation(unittest.TestCase):
    def test_skeleton_station_is_tokyo(self):
        self.assertEqual(POL["skeleton_station"], "東京")

    def test_origin_not_a_station_uses_tokyo(self):
        doc = JN.load()
        if not doc:
            self.skipTest("観測の表が無い")
        ls, _src = JN.skeleton_lines(["autumn_leaves"], "大宮", doc, POL)
        self.assertTrue(ls and ls[0].startswith("東京("), ls)
        ls, _src = JN.skeleton_lines(["autumn_leaves"], "横浜", doc, POL)     # 地点の名前の出発地は、今までどおりその地点
        self.assertTrue(ls and ls[0].startswith("横浜("), ls)

    def test_two_default_stations_stay(self):
        self.assertEqual(POL["default_stations"], ["東京", "横浜"])


if __name__ == "__main__":
    unittest.main()
