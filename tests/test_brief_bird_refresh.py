"""2026-12-15(本人の決定。12/15 の報告 9章 2・3番): 新しい形の資料の手順(ask brief)でも、野鳥の集計が古ければ取り直す。
1. 資料を作るとき(読み直しを切らないとき)、計画の型の野鳥の質問で取り直しが起きる。上限は 1 回の質問の max_requests_per_question(10)を超えない。
2. 読み直しを切った資料(--no-refresh)では取り直さない。
3. 取り直す順は、出発地の都県の地域の区域が先。ほかの都県の地域の区域は、出発地の近くの探鳥地より後。
通信はしない(取得は偽物)。"""
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB
from ikimonobiyori import observations as O

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 15, 10, 0, tzinfo=JST)
D = [date(2026, 12, 19)]
P = O.load_policy()
LIMIT = P["inat_refresh"]["max_requests_per_question"]["value"]
CATALOGS = {"birds": {"entries": []}}
REAL = O.load_spots()
BODY = {"total_results": 1, "page": 1, "per_page": 200,
        "results": [{"count": 3, "taxon": {"id": 1, "name": "Anas crecca", "preferred_common_name": "コガモ"}}]}


def birds_spots(*prefs):
    return {"spots": [{k: v for k, v in s.items() if k != "catalog_ref"} for s in REAL["spots"]
                      if s.get("subject") == "birds" and s.get("prefecture") in prefs]}


class FakeGet:
    def __init__(self):
        self.urls = []

    def __call__(self, url, *rest):
        self.urls.append(url)
        return 200, json.dumps(BODY, ensure_ascii=False), {}


def work_plan(doc, env=None):
    return json.loads((GB.brief_dir(env) / f"{doc['id']}.work" / "plan.json").read_text(encoding="utf-8"))


class BriefRefreshesBirdCounts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()                            # テストごとに空のデータ置き場(取得した集計がほかのテストに残らない)
        self.addCleanup(self.tmp.cleanup)
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}

    def test_brief_refreshes_stale_bird_counts_under_the_cap(self):
        get = FakeGet()
        doc = GB.build_refreshed("野鳥のおすすめ", env=self.env, now=NOW, inat_get=get, sleep=lambda s: None)
        ir = work_plan(doc, self.env)["inat_refresh"]
        self.assertTrue(ir.get("ran"), ir)                                  # 取り直した(テスト中でも、偽の取得を渡したときは取りに行く)
        self.assertTrue(get.urls)
        self.assertTrue(all("api.inaturalist.org" in u for u in get.urls))
        self.assertLessEqual(len(get.urls), LIMIT)                          # 1 回の質問の上限
        self.assertEqual(ir["net"]["requests"], len(get.urls))
        self.assertEqual(ir["areas"][0], "region:東京都")                   # 出発地(既定 = 東京)の都県の地域の区域が先

    def test_rebuilt_brief_does_not_fetch_again(self):
        """記録してから資料を作り直す流れ(同じ質問・open_once_hours の中)でも、取得は 1 問で上限まで。"""
        get = FakeGet()
        doc = GB.build_refreshed("野鳥のおすすめ", env=self.env, now=NOW, inat_get=get, sleep=lambda s: None)
        GB.save(doc, self.env)
        n1 = len(get.urls)
        GB.build_refreshed("野鳥のおすすめ", env=self.env, now=NOW + timedelta(minutes=5), inat_get=get, sleep=lambda s: None)
        self.assertEqual(len(get.urls), n1)
        self.assertLessEqual(len(get.urls), LIMIT)

    def test_no_refresh_brief_does_not_fetch(self):
        get = FakeGet()
        doc = GB.build_refreshed("野鳥のおすすめ", env=self.env, now=NOW, no_refresh=True, inat_get=get, sleep=lambda s: None)
        self.assertEqual(get.urls, [])
        self.assertFalse(work_plan(doc, self.env)["inat_refresh"].get("ran"))

    def test_without_a_fake_getter_tests_do_not_fetch(self):
        doc = GB.build_refreshed("野鳥のおすすめ", env=self.env, now=NOW)               # テスト中: 取りに行かず、理由を残す
        ir = work_plan(doc, self.env)["inat_refresh"]
        self.assertFalse(ir.get("ran"))
        self.assertEqual(ir.get("reason"), "under_test")

    def test_non_bird_question_does_not_fetch(self):
        get = FakeGet()
        GB.build_refreshed("今週末の紅葉の情報は?", env=self.env, now=NOW, inat_get=get, sleep=lambda s: None)
        self.assertEqual(get.urls, [])


class RefreshOrder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()                            # 集計のキャッシュが空のデータ置き場(ほかのテストの取得に左右されない)
        self.addCleanup(self.tmp.cleanup)
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}

    def plan(self, origin):
        return O.plan("birds", region="全範囲", dates=D, now=NOW, origin=origin, env=self.env)["inat_refresh"]   # 実際の名所の一覧とカタログ(座標)

    def order(self, ir):
        return [x["area"] for x in ir["areas"]] + [x["area"] for x in ir["deferred"]]

    def test_from_tokyo_the_tokyo_region_first_and_kanagawa_after_tokyo_parks(self):
        ir = self.plan("東京")
        o = self.order(ir)
        self.assertEqual(o[0], "region:東京都")
        tokyo_parks = [O.PARK_AREA_PREFIX + s["id"] for s in birds_spots("東京都")["spots"] if s.get("bird_range")]
        self.assertTrue(tokyo_parks)
        for a in tokyo_parks:                                               # 都内の探鳥地は、神奈川県の地域の区域より先
            self.assertLess(o.index(a), o.index("region:神奈川県"), a)
        kana_parks = [O.PARK_AREA_PREFIX + s["id"] for s in birds_spots("神奈川県")["spots"] if s.get("bird_range")]
        for a in kana_parks:                                                # 神奈川県の地域の区域は、神奈川の探鳥地より先
            if a in o:
                self.assertLess(o.index("region:神奈川県"), o.index(a), a)
        self.assertLessEqual(ir["planned_requests"], LIMIT)
        self.assertIn(O.PARK_AREA_PREFIX + "obs-yacho-0009", [x["area"] for x in ir["areas"]])   # 水元公園が同じ回に入る

    def test_from_yokohama_the_kanagawa_region_first(self):
        ir = self.plan("横浜")
        o = self.order(ir)
        self.assertEqual(o[0], "region:神奈川県")
        if "region:東京都" in o:
            self.assertLess(o.index("region:神奈川県"), o.index("region:東京都"))
        self.assertLessEqual(ir["planned_requests"], LIMIT)


if __name__ == "__main__":
    unittest.main()
