"""既定の出発地を東京駅にそろえる(本人の決定 2026-12-07。指示書 biyori-day-20261214 第2部)。通信しない。
- 質問で出発地を言わなければ東京(東京駅の座標 35.681, 139.767。ヤマビヨリ・ホシビヨリ・コンシェルと同じ値)
- 「横浜から」と言えば今までどおり横浜から測る
- 東京は市区町村の代表点に無いので、出発地の表から名所カタログの方針の起点(東京駅)で引ける"""
import pathlib
import tempfile
import unittest
from datetime import datetime, timezone, timedelta

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import catalog as CM
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import origins

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 14, 7, tzinfo=JST)


def classic(question):
    from ikimonobiyori import answer_run as AR
    with tempfile.TemporaryDirectory() as d:
        res = AR.run(question, now=NOW, workdir=pathlib.Path(d) / "w")
    return res["text"] if isinstance(res, dict) else str(res)


class DefaultIsTokyoStation(unittest.TestCase):
    def test_settings(self):
        self.assertEqual(origins.default_name(), "東京")
        self.assertEqual(CM.load_policy()["range_limit"]["default_origin"], "東京")
        o = next(x for x in CM.load_policy()["range_limit"]["origins"] if x["name"] == "東京")
        self.assertEqual((o["lat"], o["lon"]), (35.681, 139.767))

    def test_lookup_tokyo(self):
        o = origins.lookup("東京")
        self.assertEqual((o["lat"], o["lon"], o["prefecture"]), (35.681, 139.767, "東京都"))
        self.assertEqual(origins.lookup("横浜")["prefecture"], "神奈川県")       # 横浜は今までどおり市の代表点

    def test_brief_default_and_yokohama(self):
        d = GB.build("梅の名所を教えて", now=NOW)
        y = GB.build("横浜から梅の名所を教えて", now=NOW)
        self.assertEqual((d["origin"], d["origin_source"]), ("東京", "default"))
        self.assertEqual((y["origin"], y["origin_source"]), ("横浜", "question"))
        km = {r["name"]: r.get("distance_km") for r in d["candidates"]}
        ky = {r["name"]: r.get("distance_km") for r in y["candidates"]}
        self.assertEqual((km["湯島天満宮"], ky["湯島天満宮"]), (4, 29))
        self.assertIn("範囲は東京から片道250km前後。範囲の外の場所を書かない。", d["rules"])
        self.assertIn("範囲は横浜から片道250km前後。範囲の外の場所を書かない。", y["rules"])

    def test_classic_answer_default_and_yokohama(self):
        self.assertIn("距離は東京からの直線距離です。", classic("梅の名所を教えて"))
        self.assertIn("距離は横浜からの直線距離です。", classic("横浜から梅の名所を教えて"))


if __name__ == "__main__":
    unittest.main()
