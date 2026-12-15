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


class YokohamaStationSaysYokohama(unittest.TestCase):
    """「横浜駅から」のように出発地を言えば横浜から測る(本人の決定 2026-12-14。指示書 origin-tokyo-finish §1-2)。
    出発地を言わないと東京駅から測るので、神奈川の座標の無い名所(鎌倉の寺など)は、出発地を言ったときに出る。"""

    def test_phrasings(self):
        for q in ("横浜駅から 紅葉のおすすめ", "横浜から梅の名所を教えて", "横浜発で梅", "横浜駅発の梅",
                  "横浜駅出発で紅葉のおすすめ", "横浜出発で梅の名所", "横浜駅を出発して紅葉を見たい",
                  "出発地は横浜駅で紅葉", "横浜駅スタートで紅葉", "今週末横浜駅出発で紅葉"):
            c = origins.choose(q)
            self.assertEqual((c["origin"], c["source"]), ("横浜", "question"), q)

    def test_new_phrasings_need_a_known_place(self):
        # 足した言い方(出発・スタート・出発地は)は、出発地の表で引ける名前だけ(位置を特定できない語にしない)
        for q in ("朝早く出発して紅葉", "明日出発で紅葉", "8時出発で紅葉", "現地スタートで", "出発地を決めずに紅葉"):
            self.assertEqual(origins.choose(q)["source"], "default", q)
        self.assertEqual(origins.extract("新宿駅出発で花を見たい"), "新宿")
        # 語の一部を表で引かない(「羽田空港」→ 港区、「新横浜」→ 横浜 にしない)
        for q in ("羽田空港出発で紅葉", "成田空港スタートで紅葉", "出発地は羽田空港", "横浜港スタートで", "新横浜駅出発で紅葉", "南浦和出発で紅葉"):
            self.assertEqual(origins.choose(q)["source"], "default", q)
        self.assertEqual(origins.choose("明日横浜駅出発で")["origin"], "横浜")

    def test_origin_words_are_not_places(self):
        q = "鎌倉駅出発で紅葉"
        i = q.index("鎌倉")
        self.assertTrue(origins.is_origin_at(q, i, i + 2))
        self.assertTrue(origins.mentions_as_origin("出発地は鎌倉で紅葉", "鎌倉"))
        self.assertFalse(origins.mentions_as_origin("鎌倉の紅葉", "鎌倉"))

    def test_kanagawa_places_without_coordinates(self):
        y = GB.build("横浜駅から 紅葉のおすすめ", now=NOW)
        d = GB.build("紅葉のおすすめ", now=NOW)
        self.assertEqual((y["origin"], y["origin_source"]), ("横浜", "question"))
        ny = {r["name"]: r for r in y["candidates"]}
        nd = {r["name"] for r in d["candidates"]}
        for name in ("建長寺", "明月院", "三溪園"):
            self.assertIn(name, ny, name)
        self.assertIsNone(ny["建長寺"].get("lat"))                       # 座標の無い名所
        self.assertNotIn("建長寺", nd)                                     # 出発地を言わなければ出ない(本人が受け入れた)
        same = GB.build("横浜から紅葉のおすすめ", now=NOW)
        self.assertEqual([r["name"] for r in y["candidates"]], [r["name"] for r in same["candidates"]])

    def test_kanagawa_birds_and_ume(self):
        b = {r["name"] for r in GB.build("横浜駅から野鳥のおすすめ", now=NOW)["candidates"]}
        self.assertIn("舞岡公園", b)
        u = {r["name"]: r.get("distance_km") for r in GB.build("横浜駅から 梅の名所を教えて", now=NOW)["candidates"]}
        self.assertEqual((u["湯島天満宮"], u["曽我梅林"]), (29, 44))     # 2026-12-16: 曽我梅林に座標(所在地の住所検索)を足したので、市の代表点からの 48km → 44km
        self.assertIn("距離は横浜からの直線距離です。", classic("横浜駅から 梅の名所を教えて"))


class TokyoStationIsTheDefaultName(unittest.TestCase):
    """表示の言葉(指示書 origin-tokyo-finish §1-3): 距離の文は「東京から」のまま(ホシビヨリの「東京から直線○km」と同じ)。
    ヤマビヨリ・ホシビヨリの地図の出発地の名前「東京駅」は、「東京」と同じ出発地として受ける(コンシェルが渡しても終了コード 2 にしない)。"""

    def test_tokyo_station_argument(self):
        self.assertEqual(origins.from_argument("東京駅"), "東京")
        self.assertIsNone(origins.argument_or_none("東京駅"))             # 既定と同じ = 省いたのと同じ
        self.assertEqual(origins.from_argument("横浜駅"), "横浜")

    def test_default_line_says_tokyo(self):
        self.assertEqual(origins.choose("紅葉のおすすめ")["line"], "東京からの距離で選びました。")
        self.assertEqual(origins.choose("東京駅から紅葉のおすすめ")["origin"], "東京")


if __name__ == "__main__":
    unittest.main()
