"""場所の代表写真(2026-12-17 本人の決定): 探し方・キャッシュ・承認・リポジトリに載せるコマンド・読む順番。合成データ。通信しない。"""
import csv
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import helpers as H  # noqa: F401  (通信禁止)
from helpers import ROOT
from test_photo_fit import jpeg

from ikimonobiyori import guide, netbudget
from ikimonobiyori import place_photos as PP
from ikimonobiyori.fetch import place_photos as FP
from ikimonobiyori.fetch.live import LiveError

spec = importlib.util.spec_from_file_location("place_photos_tool", ROOT / "tools" / "place_photos.py")
TOOL = importlib.util.module_from_spec(spec)
spec.loader.exec_module(TOOL)
CM = guide.load_policy()["photos"]["commons"]
POL = PP.policy()


def claim(v, rank="normal"):
    return {"mainsnak": {"datavalue": {"value": v}}, "rank": rank}


def ent(qid, label, lat=None, lon=None, image=None, category=None, desc="", title=None, inside=()):
    c = {}
    if lat is not None:
        c["P625"] = [claim({"latitude": lat, "longitude": lon})]
    if image:
        c["P18"] = [claim(image)]
    if category:
        c["P373"] = [claim(category)]
    if inside:
        c["P131"] = [claim({"id": i}) for i in inside]
    return {"id": qid, "labels": {"ja": {"value": label}}, "descriptions": {"ja": {"value": desc}}, "claims": c,
            "sitelinks": {"jawiki": {"title": title}} if title else {}}


def page(file, lic="CC BY-SA 4.0", w=3000, h=2000, artist="<a href='x'>試験の作者</a>", cats="", desc=""):
    return {"title": "File:" + file, "imageinfo": [{
        "descriptionurl": "https://commons.wikimedia.org/wiki/File:" + file.replace(" ", "_"), "mime": "image/jpeg", "width": w, "height": h,
        "thumburl": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/x.jpg/960px-x.jpg",
        "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": artist}, "DateTimeOriginal": {"value": "2015-03-01 10:00:00"},
                        "Categories": {"value": cats}, "ImageDescription": {"value": desc}}}]}


class Net:
    """URL の種類ごとに決まった応答を返す偽の通信。送った URL を残す。"""

    def __init__(self, titles=None, search=None, ids=None, files=None, category=None, geo=None):
        self.t, self.s, self.i, self.f, self.c, self.g, self.sent = titles or {}, search or {}, ids or {}, files or {}, category or {}, geo or [], []

    def __call__(self, url):
        q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        self.sent.append(q)
        if q.get("action") == "wbsearchentities":
            doc = {"search": [{"id": x} for x in self.s.get(q["search"], [])]}
        elif "sites" in q:
            es = [self.t[x] for x in q["titles"].split("|") if x in self.t]
            doc = {"entities": {**{e["id"]: e for e in es}, "-1": {"missing": ""}}}
        elif q.get("action") == "wbgetentities":
            doc = {"entities": {x: self.i[x] for x in q["ids"].split("|") if x in self.i}}
        elif q.get("generator") == "categorymembers":
            doc = {"query": {"pages": self.c.get(q["gcmtitle"], [])}}
        elif q.get("generator") == "geosearch":
            doc = {"query": {"pages": self.g}} if self.g else {"batchcomplete": True}
        else:
            doc = {"query": {"pages": [self.f.get(x[5:], {"title": x, "missing": True}) for x in q["titles"].split("|")]}}
        return 200, json.dumps(doc), {}


def place(sid, name, pref="試験県", point=None, **kw):
    return {"spot_id": sid, "also": [], "name": name, "names": [PP.base_name(name)], "queries": [PP.base_name(name)], "prefecture": pref, "city": None,
            "point": {"lat": point[0], "lon": point[1]} if point else None, "bird": False, "wide": False, "geo": point, **kw}


def find(places, net, **kw):
    cl = FP.Client(net, None, POL["net"], sleep=lambda s: None)
    return FP.find(places, cl, cm=CM, pol=POL, same_place=PP.same_place, **kw)


class Find(unittest.TestCase):
    def test_title_then_p18_in_one_request_each(self):
        net = Net(titles={"試験梅園": ent("Q1", "試験梅園", 35.6, 139.7, image="Ume_garden.jpg", category="Ume garden", title="試験梅園")},
                  files={"Ume garden.jpg": page("Ume garden.jpg")})
        got, skipped = find([place("a", "試験梅園", point=(35.601, 139.7))], net)
        self.assertEqual(skipped, {})
        self.assertEqual((got["a"]["wikidata"], got["a"]["commons_category"]), ("Q1", "Ume garden"))
        self.assertEqual(got["a"]["photo"], {"file": "Ume garden.jpg", "source": "wikidata_p18", "author": "試験の作者", "license": "CC BY-SA 4.0", "taken": "2015-03-01",
                                             "page": "https://commons.wikimedia.org/wiki/File:Ume_garden.jpg",
                                             "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/x.jpg/960px-x.jpg"})
        self.assertEqual(len(net.sent), 2)

    def test_search_is_used_only_when_the_title_is_not_found(self):
        net = Net(search={"試験寺": ["Q2", "Q3"]}, ids={"Q2": ent("Q2", "試験寺", 36.5, 139.7, image="far.jpg"), "Q3": ent("Q3", "試験寺", 35.6, 139.7, image="near.jpg")},
                  files={"Near.jpg": page("Near.jpg"), "Far.jpg": page("Far.jpg")})
        got, _ = find([place("a", "試験寺", point=(35.6, 139.7))], net)
        self.assertEqual(got["a"]["wikidata"], "Q3")                    # 台帳の座標から遠い同じ名前の寺は使わない
        self.assertEqual([q for q in net.sent if q.get("action") == "wbsearchentities"][0]["limit"], "3")

    def test_distance_rule_is_2km_and_5km_for_wide_places(self):
        e = {"coord": (35.63, 139.7), "description": ""}               # 約 3.3km
        self.assertIsNotNone(PP.same_place(place("a", "試験寺", point=(35.6, 139.7)), e, []))
        self.assertIsNone(PP.same_place(place("a", "試験公園", point=(35.6, 139.7), wide=True), e, []))

    def test_without_a_point_the_prefecture_and_the_range_decide(self):
        p = place("a", "試験園", pref="東京都")
        self.assertIsNone(PP.same_place(p, {"coord": (35.6, 139.7), "description": "東京都の庭園"}, []))
        self.assertIsNone(PP.same_place(p, {"coord": (35.6, 139.7), "description": None}, ["港区 東京都の特別区"]))
        self.assertIsNotNone(PP.same_place(p, {"coord": (35.6, 139.7), "description": "神奈川県の庭園"}, []))
        self.assertIsNotNone(PP.same_place(p, {"coord": (43.0, 141.3), "description": "東京都の庭園"}, []))
        self.assertIsNotNone(PP.same_place(p, {"coord": None, "description": "東京都の庭園"}, []))

    def test_another_name_is_not_taken(self):                           # 「試験山」の検索で「試験山駅」
        net = Net(search={"試験山": ["Q5"]}, ids={"Q5": ent("Q5", "試験山駅", 35.6, 139.7, image="x.jpg")})
        got, _ = find([place("a", "試験山", point=(35.6, 139.7), geo=None)], net)
        self.assertIsNone(got["a"]["wikidata"])
        self.assertIsNone(got["a"]["photo"])

    def test_category_skips_maps_and_bad_licenses_and_prefers_the_named_landscape(self):
        net = Net(titles={"試験園": ent("Q1", "試験園", 35.6, 139.7, category="Shiken-en", title="試験園")},
                  category={"Category:Shiken-en": [page("試験園 案内図.jpg"), page("A.jpg", lic="GFDL"), page("B.jpg", w=2000, h=3000), page("C.jpg"), page("試験園 梅.jpg")]})
        got, _ = find([place("a", "試験園", point=(35.6, 139.7))], net)
        self.assertEqual((got["a"]["photo"]["file"], got["a"]["photo"]["source"]), ("試験園 梅.jpg", "commons_category"))

    def test_geosearch_for_places_without_an_item(self):
        net = Net(geo=[page("白鳥の池.jpg")])
        got, _ = find([place("a", "試験の郷", geo=(35.82, 140.22))], net)
        self.assertEqual(got["a"]["photo"]["source"], "commons_geosearch")
        self.assertEqual(net.sent[-1]["ggsradius"], "300")
        self.assertEqual(got["a"]["note"], POL["pick"]["nearby_note"])      # 場所の名前が無い近くの写真には、確かめのメモ
        got, _ = find([place("a", "試験の郷", geo=None)], Net(geo=[page("白鳥の池.jpg")]))
        self.assertIsNone(got["a"]["photo"])                            # 座標が無ければ位置検索をしない

    def test_p18_that_cannot_be_used_falls_back_with_a_note(self):
        net = Net(titles={"試験園": ent("Q1", "試験園", 35.6, 139.7, image="nd.jpg", category="K", title="試験園")},
                  files={"Nd.jpg": page("Nd.jpg", lic="CC BY-ND 4.0")}, category={"Category:K": [page("ok.jpg")]})
        got, _ = find([place("a", "試験園", point=(35.6, 139.7))], net)
        self.assertEqual(got["a"]["photo"]["source"], "commons_category")
        self.assertIn("ライセンス", got["a"]["note"])


class Throttle(unittest.TestCase):
    def client(self, answers):
        waits = []
        it = iter(answers)
        return FP.Client(lambda u: next(it), None, POL["net"], sleep=waits.append), waits

    def test_retry_after_then_policy_waits(self):
        cl, waits = self.client([(429, "", {"Retry-After": "7"}), (429, "", {}), (200, "{}", {})])
        self.assertEqual(cl.json("u"), {})
        self.assertEqual(waits, [7, 60])

    def test_gives_up_after_four_and_stops_after_two_in_a_row(self):
        cl, waits = self.client([(429, "", {})] * 8)
        with self.assertRaises(FP.Throttled):
            cl.json("u")
        self.assertEqual(waits, [30, 60, 120])                          # 同じ要求は 4 回まで
        with self.assertRaises(FP.StopThrottled):
            cl.json("u")

    def test_busy_answer_with_200_waits_too(self):
        cl, waits = self.client([(200, '{"error": {"code": "ratelimited"}}', {}), (200, "{}", {}), (200, '{"error": {"code": "param-missing"}}', {})])
        self.assertEqual(cl.json("u"), {})
        self.assertEqual(waits, [30])
        with self.assertRaisesRegex(FP.ParseError, "param-missing"):
            cl.json("u")

    def test_other_errors_stop(self):
        cl, waits = self.client([(503, "", {})])
        with self.assertRaises(LiveError):
            cl.json("u")
        self.assertEqual(waits, [])


class Places(unittest.TestCase):
    def test_every_spot_belongs_to_exactly_one_place(self):
        ps = PP.places()
        ids = [i for p in ps for i in [p["spot_id"], *p["also"]]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreater(len(ps), 200)
        self.assertFalse([p["name"] for p in ps if p["name"].startswith("(例)")])

    def test_query_names(self):
        q = {p["name"]: p["queries"] for p in PP.places()}
        self.assertEqual(q["鎌倉 長谷寺"], ["鎌倉 長谷寺", "長谷寺"])
        self.assertEqual(q["爪木崎の水仙"], ["爪木崎の水仙", "爪木崎"])

    def test_bird_places_have_no_fine_coordinates_in_the_data(self):
        birds = {p["spot_id"] for p in PP.places() if p["bird"]}
        for r in PP.rows():
            if r["spot_id"] in birds and r["wikidata_coord"]:
                self.assertEqual(r["wikidata_coord"], [round(x, 1) for x in r["wikidata_coord"]], r["name"])

    def test_data_file_shape(self):
        doc = PP.rows()
        ids = [i for r in doc for i in [r["spot_id"], *r["also"]]]
        self.assertEqual(len(ids), len(set(ids)))
        for r in doc:
            self.assertIn(r["status"], [None, *POL["statuses"]], r["name"])
            self.assertEqual(bool(r["photo"]), r["status"] is not None, r["name"])
            if r["photo"]:
                self.assertTrue(r["photo"]["author"] and r["photo"]["license"], r["name"])
                self.assertEqual(urlsplit(r["photo"]["page"]).hostname, "commons.wikimedia.org")
                self.assertEqual(urlsplit(r["photo"]["image_url"]).hostname, "upload.wikimedia.org")


def row(sid, name, status="approved", also=(), **kw):
    return {"spot_id": sid, "also": list(also), "name": name, "names": [name], "prefecture": "東京都", "wikidata": None, "commons_category": None,
            "photo": {"file": f"{sid}.jpg", "source": "wikidata_p18", "author": f"作者{sid}", "license": "CC BY 4.0", "taken": None,
                      "page": f"https://commons.wikimedia.org/wiki/File:{sid}.jpg", "image_url": f"https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/{sid}.jpg/960px-{sid}.jpg"},
            "status": status, "checked": "2026-12-17", "wikidata_coord": None, "note": "", **kw}


class Files(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="ikimono-pp-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.env, self.root = {"IKIMONOBIYORI_DATA_DIR": str(self.d / "data")}, self.d / "repo"
        self.root.mkdir()

    def cache(self, name, data):
        p = PP.cache_dir(self.env) / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def publish(self, rows):
        def run(jobs):                                                  # 縮小の代わりに写すだけ
            for s, t, _px, _side in jobs:
                Path(t).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(s, t)
        return TOOL.publish(rows, env=self.env, root=self.root, run=run)

    def test_only_approved_photos_are_copied_with_credits(self):
        for s in "abc":
            self.cache(f"{s}_960.jpg", jpeg(960, 640, s.encode()))
        res = self.publish([row("a", "試験園"), row("b", "候補園", "candidate"), row("c", "却下園", "rejected")])
        self.assertEqual([p.name for p in (self.root / "places").iterdir()], ["a.jpg"])
        self.assertEqual(res["files"], 1)
        text = (self.root / "CREDITS.md").read_text(encoding="utf-8")
        self.assertIn("| places/a.jpg | 試験園 | 作者a | CC BY 4.0 | https://commons.wikimedia.org/wiki/File:a.jpg |", text)
        self.assertNotIn("作者b", text)

    def test_rejected_later_is_removed(self):
        self.cache("a_640.jpg", jpeg(640, 480))
        self.publish([row("a", "試験園")])
        res = self.publish([row("a", "試験園", "rejected")])
        self.assertEqual(res["removed"], ["places/a.jpg"])
        self.assertEqual(list((self.root / "places").iterdir()), [])

    def test_stops_over_the_limit_without_writing(self):
        self.cache("a_640.jpg", jpeg(640, 480, b"x" * 100))
        pol = {**PP.policy(), "max_total_bytes": {"value": 50}}
        with unittest.mock.patch.object(PP, "policy", lambda: pol), self.assertRaises(TOOL.ToolError):
            self.publish([row("a", "試験園")])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_missing_cache_is_reported(self):
        self.assertEqual(self.publish([row("a", "試験園")])["missing"], ["試験園"])

    def test_reading_order_repo_cache_network(self):
        asked = []

        def net(url, n):
            asked.append(url)
            return jpeg(500, 333, b"net")
        r = row("a", "試験園")
        self.assertIsNone(PP.place_image(r, self.env, self.root))       # 通信できない環境: 写真なし(エラーにしない)
        self.assertTrue(PP.place_image(r, self.env, self.root, net)[1].endswith(b"net"))
        self.assertIn("/500px-", asked[0])
        self.cache("a_640.jpg", jpeg(640, 480, b"cache"))
        self.assertTrue(PP.place_image(r, self.env, self.root, net)[1].endswith(b"cache"))
        (self.root / "places").mkdir()
        (self.root / "places" / "a.jpg").write_bytes(jpeg(640, 480, b"repo"))
        self.assertTrue(PP.place_image(r, self.env, self.root, net)[1].endswith(b"repo"))
        self.assertEqual(len(asked), 1)

    def test_candidates_are_never_fetched_or_shown_by_default(self):
        c = row("b", "候補園", "candidate")
        self.assertIsNone(PP.find_row("ikimonobiyori:b", table=[c]))
        self.assertIsNone(PP.place_image(c, self.env, self.root, lambda u, n: self.fail("通信した")))
        self.cache("b_640.jpg", jpeg(640, 480))
        self.assertEqual(PP.cards([("ikimonobiyori:b", "候補園")], env=self.env, root=self.root, table=[c])["cards"], [])
        got = PP.cards([("ikimonobiyori:b", "候補園")], candidates=True, env=self.env, root=self.root, table=[c])["cards"]
        self.assertEqual(got[0]["photo"]["mark"], "[仮] 未承認の写真")
        self.assertTrue(got[0]["photo"]["data_uri"].startswith("data:image/jpeg;base64,"))

    def test_find_by_id_also_and_name(self):
        t = [row("a", "試験園(梅林)", also=["a2"]), row("b", "別園", "candidate"), row("c", "同名園"), row("d", "同名園")]
        self.assertEqual(PP.find_row("ikimonobiyori:a2", table=t)["spot_id"], "a")
        self.assertEqual(PP.find_row(None, "試験園", table=t)["spot_id"], "a")
        self.assertIsNone(PP.find_row(None, "同名園", table=t))            # 2 か所に当たる名前は使わない
        self.assertIsNone(PP.find_row(None, "無い園", table=t))

    def test_apply_review(self):
        rows = [row("a", "甲", "candidate"), row("b", "乙", "candidate"), row("c", "丙", "candidate"), row("d", "丁", "candidate")]
        p = self.d / "review.csv"
        with p.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["spot_id", "name", "file", "source", "note", "decision"])
            w.writerows([["a", "甲", "a.jpg", "", "", "approve"], ["b", "乙", "b.jpg", "", "", " Reject "], ["c", "丙", "c.jpg", "", "", ""], ["d", "丁", "old.jpg", "", "", "approve"]])
        self.assertEqual(TOOL.apply_review(rows, p), (1, 1, ["d: approve"]))
        self.assertEqual([r["status"] for r in rows], ["approved", "rejected", "candidate", "candidate"])

    def test_fetch_writes_rows_and_images_and_does_not_ask_again(self):
        net = Net(titles={"試験園": ent("Q1", "試験園", 35.612345, 139.712345, image="a.jpg", title="試験園")}, files={"A.jpg": page("A.jpg")})
        rows, saved, got = [], [], []

        def image(url, n):
            got.append(url)
            return 200, jpeg(960, 640), {}
        with unittest.mock.patch.object(TOOL, "shrink", lambda jobs: None), unittest.mock.patch.object(TOOL, "shrink_places", lambda rows, env: 0):
            for _ in range(2):
                rep = TOOL.fetch([place("a", "試験園", point=(35.61, 139.71), bird=True)], rows, net, image, save=lambda r: saved.append(len(r)), env=self.env,
                                 sleep=lambda s: None, log=lambda *a: None)
        self.assertEqual((rep["places"], rep["by_source"], len(got)), (1, {"wikidata_p18": 1}, 1))      # 画像はキャッシュにあれば取らない
        self.assertEqual((rows[0]["status"], rows[0]["wikidata_coord"]), ("candidate", [35.6, 139.7]))    # 野鳥の名所は小数 1 桁
        self.assertTrue(PP.cache_file("a", 960, self.env))


class CardsCommand(unittest.TestCase):
    def test_json_for_the_concierge(self):
        from io import StringIO
        with tempfile.TemporaryDirectory() as d:
            p = PP.cache_dir({"IKIMONOBIYORI_DATA_DIR": d}) / "a_640.jpg"
            p.parent.mkdir(parents=True)
            p.write_bytes(jpeg(640, 480))
            out = StringIO()
            with unittest.mock.patch.dict("os.environ", {"IKIMONOBIYORI_DATA_DIR": d}), unittest.mock.patch("sys.stdout", out), \
                    unittest.mock.patch.object(PP, "rows", lambda path=None: [row("a", "試験園"), row("b", "候補園", "candidate")]):
                self.assertEqual(guide.main(["place-photos", "--place", "ikimonobiyori:a|試験園", "--place", "候補園", "--json"]), 0)
        doc = json.loads(out.getvalue())
        self.assertEqual(doc["schema"], "ikimono-place-photo-cards/1")
        self.assertEqual([(c["ref"], c["name"]) for c in doc["cards"]], [("ikimonobiyori:a", "試験園")])
        self.assertEqual({k: v for k, v in doc["cards"][0]["photo"].items() if k != "data_uri"},
                         {"author": "作者a", "license": "CC BY 4.0", "page": "https://commons.wikimedia.org/wiki/File:a.jpg", "mark": None})


class NoNetworkInTests(unittest.TestCase):
    def test_page_fetcher_is_refused_under_test(self):
        self.assertTrue(netbudget.refusal())
        self.assertIsNone(PP.page_fetcher())

    def test_fetch_command_needs_live(self):
        from io import StringIO
        with unittest.mock.patch("sys.stderr", StringIO()):
            self.assertEqual(TOOL.main(["fetch"]), 2)
            self.assertEqual(TOOL.main(["fetch", "--live", "--max-requests", "5"]), 2)


if __name__ == "__main__":
    sys.exit(unittest.main())
