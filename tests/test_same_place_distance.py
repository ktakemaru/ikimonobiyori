"""名所の座標(大字の代表点・粗く丸めた野鳥の場所)と、同じ場所の距離を 1 つにそろえること(2026-12-16 夜)。通信なし。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_materials as GM
from ikimonobiyori import pending_sources as PS


class ApproximatePoints(unittest.TestCase):
    def test_town_level_points_say_so(self):
        cat = GB._place_index()["catalog"]
        for n in ("0050", "0058", "0075", "0076", "0081", "0082", "0084", "0088"):
            e = cat["hana-" + n]
            self.assertIn("おおよその位置(大字の代表点)", e["point"]["source"], n)
            self.assertEqual(e["location_precision"], "area_10km", n)

    def test_bird_park_flowers_have_no_exact_point(self):
        ix = GB._place_index()
        self.assertIsNone(GB._point(ix["catalog"]["hana-0031"].get("point")))
        for sid in ("obs-kouyou-0056", "obs-kouyou-0079"):
            self.assertFalse((ix["spots"][sid].get("point") or {}).get("source"), sid)


class BirdPoints(unittest.TestCase):
    def row(self, **kw):
        return {"name": "多々良沼", "prefecture": "群馬県", "subject": "birds", **dict.fromkeys(GB.PLACE_KEYS), **kw}

    def test_rounded_point_only_for_the_bird_place(self):
        c = GB.cfg()
        bird, flower, other = self.row(), self.row(subject="flowers"), self.row(prefecture="千葉県")
        GB.fill_places_by_name([bird, flower, other], c)
        self.assertEqual((bird["lat"], bird["lon"], bird["coord_precision"], bird["coord_source"]),
                         (36.3, 139.5, "area_10km", "observation_spot_coarsened"))
        self.assertIsNone(flower["lat"])
        self.assertIsNone(other["lat"])

    def test_motono(self):
        """本埜白鳥の郷(本人の確認 2026-12-17): 距離は小数 2 桁の位置から測り、資料には小数 1 桁に丸めた座標だけを出す。"""
        r = self.row(name="本埜白鳥の郷", prefecture="千葉県")
        GB.fill_places_by_name([r], GB.cfg())
        self.assertEqual((r["lat"], r["lon"], r["coord_precision"]), (35.8, 140.2, "area_10km"))
        self.assertEqual(GM.place_info("本埜白鳥の郷")["point"], {"lat": 35.82, "lon": 140.22})
        for x in GB.cfg()["concierge_fields"]["bird_points"]:
            if x.get("bird_range"):
                pt = x["bird_range"]
                self.assertEqual((x["lat"], x["lon"]), GB._coarsened((pt["lat"], pt["lon"]), x["precision"]), x["name"])

    def test_table_holds_rounded_values_only(self):
        for x in GB.cfg()["concierge_fields"]["bird_points"]:
            self.assertEqual((x["lat"], x["lon"]), GB._coarsened((x["lat"], x["lon"]), x["precision"]), x["name"])


class AddedCandidates(unittest.TestCase):
    """手元の今年の現況だけからあとで足した候補にも、ID・座標の欄がある(2026-12-17)。"""
    def fill(self, name, prefecture, subject):
        r = {"name": name, "prefecture": prefecture, "subject": subject, "basis": "current"}
        self.assertEqual(GB.add_missing_place_fields([r], GB.cfg()), 1)
        self.assertLessEqual(set(GB.PLACE_KEYS), set(r))
        return r

    def test_other_subject_gives_the_point_only(self):
        r = self.fill("熱海梅園", "静岡県", "autumn_leaves")
        self.assertEqual((r["lat"], r["lon"], r["coord_source"], r["place_id"]), (35.1, 139.06, "catalog", None))

    def test_same_subject_gives_the_id(self):
        r = self.fill("箱根美術館", "神奈川県", "autumn_leaves")
        self.assertIsNotNone(r["lat"])
        self.assertTrue(r["place_id"].startswith("ikimonobiyori:obs-kouyou-"))

    def test_birds_are_rounded(self):
        self.assertEqual(self.fill("本埜白鳥の郷", "千葉県", "birds")["lat"], 35.8)

    def test_unknown_place_is_null(self):
        for name, pref, subject in (("長嶺大池", "新潟県", "birds"), ("宮ノ下", "神奈川県", "autumn_leaves"), ("熱海梅園", "千葉県", "autumn_leaves"),
                                    ("熱海梅園", "静岡県", "birds")):
            self.assertEqual({self.fill(name, pref, subject)[k] for k in GB.PLACE_KEYS}, {None}, name)

    def test_complete_candidates_are_left_alone(self):
        r = {"name": "熱海梅園", "prefecture": "静岡県", "subject": "autumn_leaves", **dict.fromkeys(GB.PLACE_KEYS)}
        self.assertEqual(GB.add_missing_place_fields([r], GB.cfg()), 0)
        self.assertIsNone(r["lat"])


class OneDistance(unittest.TestCase):
    def test_names_with_and_without_the_bracket_share_one_point(self):
        a, b = GM.place_info("手賀沼"), GM.place_info("手賀沼(我孫子市鳥の博物館の周辺)")
        self.assertEqual(a["point"], b["point"])
        self.assertEqual(GM.straight_km("手賀沼", "東京")[0], GM.straight_km("手賀沼(我孫子市鳥の博物館の周辺)", "東京")[0])

    def test_bracket_name_without_a_point_is_left_alone(self):
        ix = {"沼": {"prefecture": "千葉県", "city": None, "point": {"lat": 35.12, "lon": 140.12}},
              "沼(北の岸)": {"prefecture": "千葉県", "city": None, "point": None},
              "沼(南の岸)": {"prefecture": "千葉県", "city": None, "point": {"lat": 35.1, "lon": 140.1}},
              "沼(別の県)": {"prefecture": "茨城県", "city": None, "point": {"lat": 36.1, "lon": 140.1}}}
        GM._share_points(ix)
        self.assertIsNone(ix["沼(北の岸)"]["point"])
        self.assertEqual(ix["沼(南の岸)"]["point"], {"lat": 35.12, "lon": 140.12})
        self.assertEqual(ix["沼(別の県)"]["point"], {"lat": 36.1, "lon": 140.1})

    def test_pending_page_uses_the_same_point(self):
        km = GM.straight_km("熱海梅園", "東京")[0]
        self.assertEqual(PS._km({"place": {"name": "熱海梅園", "city": "熱海市", "lat": 35.1, "lon": 139.1}}, "東京")[0], km)

    def test_fact_line_follows_the_candidate(self):
        rows = [{"place": "A園", "content": "A園(東京都墨田区) 約4km"}, {"place": "A園", "content": "A園: 駅から約4km"},
                {"place": "B園", "content": "B園(東京都墨田区) 約4km"}]
        GB._one_distance(rows, [{"name": "A園", "distance_km": 6}, {"name": "B園", "distance_km": None}])
        self.assertEqual([r["content"] for r in rows], ["A園(東京都墨田区) 約6km", "A園: 駅から約4km", "B園(東京都墨田区) 約4km"])


if __name__ == "__main__":
    unittest.main()
