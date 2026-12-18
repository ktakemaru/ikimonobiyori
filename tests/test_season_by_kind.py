"""2026-12-18(長時間の作業 その2 の 2。仮): 1 つの名所に種類の違う記録(彼岸花と梅など)があるとき、種類を聞いた質問では、
その種類を言う記録(と種類を書いていない記録)の時期だけを使う。府中市郷土の森博物館の梅に、彼岸花の「9月中旬〜10月上旬」が出ていた。
種類を聞かない質問(場所の時期)は今までどおり。合成データ(通信しない)。"""
import unittest
from datetime import datetime, timezone, timedelta

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide

NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone(timedelta(hours=9)))
LATER = datetime(2026, 12, 19, 9, 0, tzinfo=timezone(timedelta(hours=9)))
P = guide.load_policy()

HIGAN = {"text": "例年9月中旬〜10月上旬", "from": "9月中旬", "to": "10月上旬"}
UME = {"text": "花ごよみで梅は1月〜3月", "from": "1月", "to": "3月"}


def rec(url, kinds, season=None, now=NOW, name="試験の森", theme="花"):
    it = {"theme": theme, "name": name, "prefecture": "東京都", "municipality": "府中市", "kinds": kinds, "url": url, "origin": "fetch"}
    if season:
        it["season"] = season
    assert not guide.validate_item(it, P), guide.validate_item(it, P)
    return guide.make_candidate(it, P, now)


def build(records):
    entries = guide.build_entries(records, {}, P, guide.catalog_mod.load_policy(), reviews={}, retired={"urls": set(), "names": {}})
    return {e["name"]: e for e in entries}


def two_kinds():
    # 彼岸花の記録が先に読まれ(同じ区分なら古いものが先)、梅の時期の記録はあと
    return build([rec("https://a.example.jp/higan", ["彼岸花"], HIGAN), rec("https://b.example.org/ume", ["梅"]),
                  rec("https://c.example.net/ume", ["梅"], UME, now=LATER)])["試験の森"]


class SeasonByKind(unittest.TestCase):
    def test_place_season_is_unchanged(self):
        self.assertEqual(two_kinds()["season"]["text"], HIGAN["text"])

    def test_asked_kind_uses_its_own_season(self):
        e = two_kinds()
        self.assertEqual(guide.season_for_kinds(e, ["梅"])["text"], UME["text"])
        self.assertEqual(guide.season_for_kinds(e, ["彼岸花"])["text"], HIGAN["text"])
        self.assertEqual(guide.season_for_kinds(e, None)["text"], HIGAN["text"])

    def test_only_kinds_that_differ_are_kept(self):
        self.assertEqual(sorted(two_kinds()["season_by_kind"]), ["梅"])

    def test_birds_are_unchanged(self):
        e = build([rec("https://a.example.jp/b1", ["コガモ"], HIGAN, theme="野鳥"), rec("https://b.example.org/b2", ["チュウヒ"], theme="野鳥")])["試験の森"]
        self.assertNotIn("season_by_kind", e)
        self.assertEqual(guide.season_for_kinds(e, ["チュウヒ"])["text"], HIGAN["text"])

    def test_kind_without_season_has_none(self):
        e = build([rec("https://a.example.jp/higan", ["彼岸花"], HIGAN), rec("https://b.example.org/ume", ["梅"])])["試験の森"]
        self.assertIsNone(guide.season_for_kinds(e, ["梅"]))

    def test_records_without_kinds_count_for_every_kind(self):
        e = build([rec("https://a.example.jp/any", [], UME), rec("https://b.example.org/ume", ["梅"])])["試験の森"]
        self.assertEqual(guide.season_for_kinds(e, ["梅"])["text"], UME["text"])

    def test_one_kind_place_is_unchanged(self):
        e = build([rec("https://a.example.jp/ume", ["梅"], UME), rec("https://b.example.org/ume", ["梅"])])["試験の森"]
        self.assertNotIn("season_by_kind", e)
        self.assertEqual(guide.season_for_kinds(e, ["梅"]), e["season"])

    def test_find_uses_the_kind_season(self):
        e = {**two_kinds(), "approval": {"state": "provisional"}, "range": {"status": "in_range"}, "tier": "curated"}
        e["kinds"] = [{**k, "shown": True} for k in e["kinds"]]
        e["season_by_kind"]["梅"]["shown"] = True
        out = guide.find([e], themes=["花"], kinds=["梅"], on=datetime(2027, 2, 20).date())
        self.assertEqual([x["season"]["text"] for x in out["recommend"]], [UME["text"]])
        out = guide.find([e], themes=["花"], kinds=["彼岸花"], on=datetime(2027, 2, 20).date())
        self.assertFalse(out["recommend"])


if __name__ == "__main__":
    unittest.main()
