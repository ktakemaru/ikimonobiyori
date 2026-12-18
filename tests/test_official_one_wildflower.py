"""野の花・高山の花は、運営者の発信(A)1 件が花の名前と例年の時期を書いていれば定評にし、種類と時期を出す(本人の方針 2026-12-18)。
通信なし。合成のデータだけ(URL の形は使うが、読まない)。"""
import unittest
from datetime import datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import catalog, guide

P = guide.load_policy()
CP = catalog.load_policy()
NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone(timedelta(hours=9)))
PLACES = {("東京都", "試験区"): {"prefecture": "東京都", "municipality": "試験区", "lat": 35.70, "lon": 139.70, "qid": "Q1"}}
SEASON = {"text": "例年3月下旬から4月上旬", "from": "3月下旬", "to": "4月上旬"}


def item(url, kinds, season=SEASON, **kw):
    it = {"theme": "花", "name": "試験の森", "prefecture": "東京都", "municipality": "試験区", "url": url, "kinds": kinds, **kw}
    if season:
        it["season"] = season
    return it


def build(*items):
    rows = [guide.make_candidate(it, P, NOW) for it in items]
    return {e["name"]: e for e in guide.build_entries(rows, PLACES, P, CP)}["試験の森"]


class OfficialOne(unittest.TestCase):
    def test_one_official_page_with_season_is_curated_and_shown(self):
        e = build(item("https://www.city.example.lg.jp/kanko/katakuri.html", ["カタクリ"]))
        self.assertEqual(e["tier"], "curated")
        self.assertTrue(e["season"]["shown"])
        self.assertTrue(all(k["shown"] for k in e["kinds"] if k["kind"] == "カタクリ"))

    def test_needs_the_season(self):
        self.assertEqual(build(item("https://www.city.example.lg.jp/kanko/katakuri.html", ["カタクリ"], season=None))["tier"], "reference")

    def test_needs_an_official_page(self):
        self.assertEqual(build(item("https://rurubu.jp/a", ["カタクリ"]))["tier"], "reference")

    def test_other_flowers_keep_three_publishers(self):
        e = build(item("https://www.city.example.lg.jp/kanko/ajisai.html", ["あじさい"]))
        self.assertEqual(e["tier"], "reference")
        self.assertFalse(e["season"]["shown"])


class FlowerWords(unittest.TestCase):
    def test_wildflower_names_resolve(self):
        for w, k in (("コマクサ", "コマクサ"), ("水芭蕉", "ミズバショウ"), ("すずらん", "スズラン"), ("片栗", "カタクリ")):
            self.assertIn(k, P["words"][w]["kinds"], w)


if __name__ == "__main__":
    unittest.main()
