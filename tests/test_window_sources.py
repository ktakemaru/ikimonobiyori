"""指示書 window-ume §1(本人の決定 7 番 2026-12-14): 2 つ目からの窓は、その窓に重なる時期を言う出どころを窓ごとに数え、
表示の条件(独立した出どころ 2 件など。1 つ目の窓と同じ)を満たす窓の月だけ「いま」。満たさない窓の月は「時期は未確認」。
1 つ目の窓の扱いは変えない。合成データ(通信しない)。"""
import unittest
from datetime import datetime, timezone, timedelta

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide, guide_page

NOW = datetime(2026, 12, 14, 9, 0, tzinfo=timezone(timedelta(hours=9)))
P = guide.load_policy()


def rec(url, season, name="試験の花", theme="桜"):
    it = {"scope": "kind", "theme": theme, "name": name, "kinds": [name], "url": url, "season": season, "origin": "fetch"}
    assert not guide.validate_item(it, P), guide.validate_item(it, P)
    return guide.make_candidate(it, P, NOW)


def build(records):
    entries = guide.build_entries(records, {}, P, guide.catalog_mod.load_policy(), reviews={}, retired={"urls": set(), "names": {}})
    return {e["name"]: e for e in entries}


def months(e):
    return "".join({"now": "o", "out": "x", "unknown": "?"}[guide_page.season_state(e, m)] for m in range(1, 13))


TWO = {"text": "11〜12月と4月", "from": "11月", "to": "12月", "periods": [{"from": "11月", "to": "12月"}, {"from": "4月", "to": "4月"}]}
AUTUMN = {"text": "11月〜12月", "from": "11月", "to": "12月"}
SPRING = {"text": "4月にも咲く", "from": "4月", "to": "4月"}


class WindowSources(unittest.TestCase):
    def test_second_window_with_one_source_is_unknown(self):
        e = build([rec("https://a.example.jp/1", TWO), rec("https://b.example.org/2", AUTUMN)])["試験の花"]
        self.assertEqual([w["shown"] for w in e["season"]["windows"]], [True, False])
        self.assertEqual(e["season"]["windows"][1]["independent_sources"], 1)
        self.assertEqual(months(e), "xxx?" + "x" * 6 + "oo")

    def test_second_window_with_two_sources_is_now(self):
        e = build([rec("https://a.example.jp/1", TWO), rec("https://b.example.org/2", AUTUMN),
                   rec("https://c.example.net/3", SPRING)])["試験の花"]
        self.assertEqual([w["shown"] for w in e["season"]["windows"]], [True, True])
        self.assertEqual(months(e)[3], "o")

    def test_single_window_unchanged(self):
        e = build([rec("https://a.example.jp/1", AUTUMN), rec("https://b.example.org/2", AUTUMN)])["試験の花"]
        self.assertNotIn("windows", e["season"])
        self.assertTrue(e["season"]["shown"])
        self.assertEqual(months(e), "x" * 10 + "oo")

    def test_find_does_not_recommend_unshown_window(self):
        """見つける(find)の「おすすめ」も、出どころの足りない窓では出さない(catalog_windows は表示してよい窓だけ)。"""
        se = {"window": {"start": "11-01", "end": "12-31"},
              "windows": [{"start": "11-01", "end": "12-31", "shown": True}, {"start": "04-01", "end": "04-30", "shown": False}]}
        self.assertEqual(guide.catalog_windows(se), [("11-01", "12-31")])
        self.assertEqual(guide.catalog_windows(se, shown_only=False), [("11-01", "12-31"), ("04-01", "04-30")])
        self.assertEqual(guide.unshown_windows(se), [("04-01", "04-30")])


if __name__ == "__main__":
    unittest.main()
