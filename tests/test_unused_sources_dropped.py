"""使わない出典(ウェザーニュースなど)の記録は、名所の出どころの数・段階・時期に数えない(本人の決定 2026-12-18)。
記録と出どころの一覧には残す(段階69 の「データは消さない」)。
通信なし。合成のデータだけ(URL の形は使うが、読まない)。"""
import unittest
from datetime import datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import catalog, guide

P = guide.load_policy()
CP = catalog.load_policy()
NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone(timedelta(hours=9)))
PLACES = {("東京都", "試験区"): {"prefecture": "東京都", "municipality": "試験区", "lat": 35.70, "lon": 139.70, "qid": "Q1"}}


def item(url, **kw):
    return {"theme": "桜", "name": "試験の公園", "prefecture": "東京都", "municipality": "試験区", "url": url, **kw}


def build(*items):
    rows = [guide.make_candidate(it, P, NOW) for it in items]
    return {e["name"]: e for e in guide.build_entries(rows, PLACES, P, CP)}


class UnusedSourcesDropped(unittest.TestCase):
    def test_weathernews_is_not_counted(self):
        e = build(item("https://rurubu.jp/a"), item("https://www.walkerplus.com/b"),
                  item("https://weathernews.jp/sakura/spot/1/"))["試験の公園"]
        self.assertTrue(any("weathernews.jp" in s["url"] for s in e["sources"]))     # 一覧には残す
        two = build(item("https://rurubu.jp/a"), item("https://www.walkerplus.com/b"))["試験の公園"]
        self.assertEqual(e["tier"], two["tier"])                                      # 段階は、ウェザーニュースが無いときと同じ
        self.assertEqual(e["kinds"], two["kinds"])

    def test_season_from_weathernews_is_not_used(self):
        e = build(item("https://rurubu.jp/a"),
                  item("https://weathernews.jp/sakura/spot/1/", season={"text": "例年3月下旬", "from": "3月下旬", "to": "3月下旬"}))["試験の公園"]
        self.assertFalse(e.get("season"))

    def test_place_only_from_unused_sources_is_not_curated(self):
        e = build(item("https://weathernews.jp/a"), item("https://tenki.jp/b"), item("https://rurubu.jp/c"))["試験の公園"]
        self.assertNotEqual(e["tier"], "curated")

    def test_restricted_state_sources_are_kept(self):
        # 山と溪谷オンライン(状態の語だけ使える出典)は、この決まりでは外さない
        e = build(item("https://www.yamakei-online.com/yk/a"), item("https://rurubu.jp/a"))["試験の公園"]
        self.assertTrue(any("yamakei-online.com" in s["url"] for s in e["sources"]))


if __name__ == "__main__":
    unittest.main()
