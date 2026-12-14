"""2026-12-15(本人の決定 2026-12-14): 野鳥の地域の表(park_birds.regional_areas)に東京の分を足す。通信しない。iNaturalist の応答は合成。
1. 方針に東京都の地域の区域がある(神奈川県と同じ形・小数1桁・仮置き)。神奈川県の区域は変わらない。
2. 名所の一覧に都内の探鳥地がある(リポジトリにある座標・区域だけ。座標は出典つき)。
3. 東京から聞いたとき、都内の探鳥地の季節らしさは東京都の地域の区域で決める(取り直しの計画でも先に取る)。
4. 横浜から(神奈川の探鳥地だけ)は今までどおり神奈川県の区域で、東京都の区域を使わない。"""
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import observations as O
from ikimonobiyori import profiles as PR
from ikimonobiyori.config import load_config
from ikimonobiyori.engine import round_coord
from ikimonobiyori.fetch.cache import Cache
from ikimonobiyori.paths import data_path

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 14, 10, 0, tzinfo=JST)
D = [date(2026, 12, 19)]
P = O.load_policy()
PB = P["park_birds"]
PROF = PR.load_profiles()["birds"]
CFG = load_config()
CATALOGS = {"birds": {"entries": []}}
REAL = O.load_spots()


def spots(pref):
    """実際の名所の一覧から、その都県の野鳥の探鳥地だけ(catalog_ref は外す。合成のカタログで引かないため)。"""
    return {"spots": [{k: v for k, v in s.items() if k != "catalog_ref"} for s in REAL["spots"]
                      if s.get("subject") == "birds" and s.get("prefecture") == pref]}


def sc(rows):
    return {"total_results": len(rows), "page": 1, "per_page": 200,
            "results": [{"count": n, "taxon": {"id": tid, "name": sci, "preferred_common_name": ja}} for tid, sci, ja, n in rows]}


class TokyoRegionInPolicy(unittest.TestCase):
    def test_tokyo_region_has_the_same_shape_as_kanagawa(self):
        ra = PB["regional_areas"]
        self.assertEqual(O.region_area_id("東京都"), "region:東京都")
        self.assertEqual(O.region_area_id("神奈川県"), "region:神奈川県")
        self.assertEqual(set(ra["東京都"]), set(ra["神奈川県"]))
        t = ra["東京都"]
        self.assertEqual(t["location_precision"], "area_10km")
        self.assertTrue(t["provisional"])
        self.assertTrue(t["source"])
        self.assertEqual(round_coord(t["lat"], "area_10km"), t["lat"])          # 地域の区域は小数1桁
        self.assertEqual(round_coord(t["lon"], "area_10km"), t["lon"])

    def test_kanagawa_region_is_unchanged(self):
        k = PB["regional_areas"]["神奈川県"]
        self.assertEqual((k["id"], k["lat"], k["lon"], k["radius_km"]), ("region:神奈川県", 35.4, 139.5, 30))


class TokyoSpotsFromRepoData(unittest.TestCase):
    def test_tokyo_bird_spots_exist_with_sourced_ranges(self):
        tk = spots("東京都")["spots"]
        self.assertTrue(tk)
        for s in tk:
            self.assertTrue(s.get("bird_range") or s.get("bird_area"), s["id"])
            if s.get("bird_range"):
                self.assertTrue(s["bird_range"].get("source"), s["id"])          # 座標は出典つき
                a = O.park_area(s, P)
                self.assertEqual(O.region_area_id(s["prefecture"]), "region:東京都")
                self.assertEqual(a["id"], O.PARK_AREA_PREFIX + s["id"])

    def test_mizumoto_range_is_the_rounded_point_of_the_autumn_spot(self):
        """水元公園の探鳥地の範囲は、紅葉の名所の座標(Wikidata)を小数2桁に丸めたもの(新しい座標を足していない)。"""
        bird = next(s for s in REAL["spots"] if s.get("subject") == "birds" and s["name"] == "水元公園")
        leaf = next(s for s in REAL["spots"] if s.get("subject") == "autumn_leaves" and s["name"] == "水元公園")
        prec = PB["range"]["location_precision"]
        self.assertEqual((bird["bird_range"]["lat"], bird["bird_range"]["lon"]),
                         (round_coord(leaf["point"]["lat"], prec), round_coord(leaf["point"]["lon"], prec)))

    def test_tokyo_region_circle_contains_the_tokyo_parks(self):
        t = PB["regional_areas"]["東京都"]
        for s in spots("東京都")["spots"]:
            a = O.park_area(s, P) or O._area_by_id(s.get("bird_area"))
            self.assertIsNotNone(a, s["id"])
            rl = O.catalog_mod.load_policy()["range_limit"]
            km = O.catalog_mod.distance_km(t["lat"], t["lon"], a["lat"], a["lon"], rl["earth_radius_km"])
            self.assertLessEqual(km, t["radius_km"], s["id"])


class TokyoSpotsWithAddressCoordinates(unittest.TestCase):
    """2026-12-15(本人の決定。12/15 の報告 9章 4番): 所在地(公的なページ)と国土地理院の住所検索で座標を付けた都内の探鳥地。"""
    ADDED = {"obs-yacho-0011": "東京港野鳥公園", "obs-yacho-0012": "石神井公園", "obs-yacho-0013": "明治神宮", "obs-yacho-0014": "多摩川河口"}

    def test_added_spots_have_address_and_gsi_sources(self):
        prec = PB["range"]["location_precision"]
        by = {s["id"]: s for s in REAL["spots"]}
        for sid, name in self.ADDED.items():
            s = by[sid]
            self.assertEqual((s["name"], s["subject"], s["prefecture"]), (name, "birds", "東京都"))
            br = s["bird_range"]
            self.assertIn("所在地:", br["source"])
            self.assertIn("国土地理院 住所検索", br["source"])
            self.assertEqual((round_coord(br["lat"], prec), round_coord(br["lon"], prec)), (br["lat"], br["lon"]))   # 丸めた値だけ

    def test_inokashira_is_added_with_the_house_number_of_the_park_office(self):
        s = next(x for x in REAL["spots"] if x["id"] == "obs-yacho-0015")
        self.assertEqual((s["name"], s["city"]), ("井の頭恩賜公園", "武蔵野市"))
        self.assertIn("御殿山1-18-31", s["bird_range"]["source"])
        self.assertIn("国土地理院 住所検索", s["bird_range"]["source"])
        self.assertIsNone(s["bird_range"]["radius_km"])                  # 半径は既定(前回の 4 か所と同じ)
        self.assertIn("案内所", s["note"])

    def test_tokyo_port_spot_points_to_the_catalog_entry(self):
        s = next(x for x in REAL["spots"] if x["id"] == "obs-yacho-0011")
        self.assertEqual(s["catalog_ref"], "yacho-0001")                  # 今年の現況(レンジャーブログ)は今までどおりカタログから

    def test_tokyo_port_keeps_the_practical_info_of_the_catalog_entry(self):
        """観察の名所(obs-yacho-0011)にしても、カタログの id(yacho-0001)に付けた実用情報(開園時間・アクセス)が出る。"""
        now = datetime(2026, 12, 15, 10, 0, tzinfo=JST)
        with tempfile.TemporaryDirectory() as t:
            d = O.facts("birds", region="全範囲", dates=D, now=now, origin="東京", env={"IKIMONOBIYORI_DATA_DIR": t})
        c = next(x for x in d["candidates"] if x["id"] == "obs-yacho-0011")
        texts = [p["text"] for p in c.get("practical") or []]
        self.assertTrue(any(x.startswith("開園") for x in texts), texts)

    def test_places_without_house_numbers_are_not_added(self):
        names = {s["name"] for s in REAL["spots"] if s.get("subject") == "birds"}
        # 2026-12-16(本人の決定。12/15 の報告 10章 2番): 井の頭恩賜公園は GO TOKYO の所在地(番地まで。公園の案内所)で足した
        # (前は「所在地に番地が無い(座標未確認)」で足していないことを確かめていた)。不忍池は今までどおり
        self.assertNotIn("不忍池", names)                                  # 台帳に承認済みの上野恩賜公園のページが無い


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}
        self.cache = Cache(data_path(CFG["cache"]["dir"], self.env))

    def put_area(self, a, d, window, year, contrast=None):
        a = O._rounded(a, PROF)
        qs = O._inat_queries(a, d, PROF, CFG)
        bodies = [window] + ([contrast or sc([(1, "Milvus migrans", "トビ", 300)])] if len(qs) > 1 else [])
        for q, body in zip(qs, bodies):
            self.cache.put(url=q["url"], params=q["params"], body=json.dumps(body, ensure_ascii=False), source="iNaturalist API",
                           fetched_at="2026-12-14T08:00:00+09:00")
        q = O._baseline_q(a, d, PROF, CFG)
        self.cache.put(url=q["url"], params=q["params"], body=json.dumps(year, ensure_ascii=False), source="iNaturalist API",
                       fetched_at="2026-12-14T08:00:00+09:00")


class TokyoRegionIsUsed(Base):
    def test_refresh_plan_from_tokyo_fetches_the_tokyo_region_first(self):
        ir = O.plan("birds", region="都内", dates=D, now=NOW, origin="東京", env=self.env, spots_doc=spots("東京都"), catalogs=CATALOGS)["inat_refresh"]
        names = [x["area"] for x in ir["areas"]]
        self.assertEqual(names[0], "region:東京都")
        self.assertNotIn("region:神奈川県", names + [x["area"] for x in ir["deferred"]])
        self.assertLessEqual(ir["planned_requests"], P["inat_refresh"]["max_requests_per_question"]["value"])

    def test_refresh_plan_from_yokohama_is_unchanged(self):
        ir = O.plan("birds", region="神奈川", dates=D, now=NOW, origin="横浜", env=self.env, spots_doc=spots("神奈川県"), catalogs=CATALOGS)["inat_refresh"]
        names = [x["area"] for x in ir["areas"]] + [x["area"] for x in ir["deferred"]]
        self.assertEqual(ir["areas"][0]["area"], "region:神奈川県")
        self.assertNotIn("region:東京都", names)

    def test_tokyo_park_birds_use_the_tokyo_region(self):
        sp = spots("東京都")
        park = next(s for s in sp["spots"] if s.get("bird_range"))
        win = sc([(8, "Streptopelia orientalis", "キジバト", 3), (2, "Phoenicurus auroreus", "ジョウビタキ", 2), (1, "Milvus migrans", "トビ", 20)])
        yr = sc([(8, "Streptopelia orientalis", "キジバト", 5), (2, "Phoenicurus auroreus", "ジョウビタキ", 4), (1, "Milvus migrans", "トビ", 200)])
        self.put_area(O.park_area(park, P), D[0], win, yr)
        self.put_area(O._area_by_id("region:東京都"), D[0],
                      sc([(8, "Streptopelia orientalis", "キジバト", 100), (2, "Phoenicurus auroreus", "ジョウビタキ", 60), (1, "Milvus migrans", "トビ", 100)]),
                      sc([(8, "Streptopelia orientalis", "キジバト", 1200), (2, "Phoenicurus auroreus", "ジョウビタキ", 150), (1, "Milvus migrans", "トビ", 1200)]),
                      contrast=sc([(8, "Streptopelia orientalis", "キジバト", 300), (1, "Milvus migrans", "トビ", 300)]))
        f = next(c for c in O.facts("birds", region="都内", dates=D, now=NOW, origin="東京", env=self.env, spots_doc=sp, catalogs=CATALOGS)["candidates"]
                 if c["id"] == park["id"])
        self.assertEqual(f["inat"]["region"]["name"], "東京都")
        self.assertEqual(f["park_birds"][0]["name"], "ジョウビタキ")
        self.assertIn("東京都", f["park_birds"][0]["why"])


if __name__ == "__main__":
    unittest.main()
