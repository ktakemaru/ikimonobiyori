"""2026-12-16 の指示書(第5部 5-2。仮置き)の小さい直し。通信しない。一時のデータ置き場にだけ書く。"""
import unittest
from datetime import date, datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)
from test_cand_subject import NOW, SUBJECTS, _Env

from ikimonobiyori import answer_run as AR
from ikimonobiyori import guide_brief as GB

JST = timezone(timedelta(hours=9))


def at(*a):
    return datetime(*a, tzinfo=JST)


class YearEnd(unittest.TestCase):
    """#5: 「年末年始」は 12/28〜1/4。"""

    def days(self, now, q="年末年始のおすすめを教えて"):
        periods, defaulted = AR.resolve_dates(q, now)
        self.assertEqual((len(periods), defaulted), (1, False))
        return periods[0][0], periods[0][-1], len(periods[0])

    def test_december_reads_this_year_end(self):
        self.assertEqual(self.days(at(2026, 12, 16, 10)), (date(2026, 12, 28), date(2027, 1, 4), 8))
        self.assertEqual(self.days(at(2026, 7, 1, 10)), (date(2026, 12, 28), date(2027, 1, 4), 8))

    def test_inside_the_period_counts_the_rest(self):
        self.assertEqual(self.days(at(2026, 12, 30, 9)), (date(2026, 12, 30), date(2027, 1, 4), 6))
        self.assertEqual(self.days(at(2026, 12, 31, 18)), (date(2027, 1, 1), date(2027, 1, 4), 4))      # 16:00 以降は明日から
        self.assertEqual(self.days(at(2027, 1, 2, 9)), (date(2027, 1, 2), date(2027, 1, 4), 3))

    def test_after_january_4_reads_the_next_year_end(self):
        self.assertEqual(self.days(at(2027, 1, 5, 9)), (date(2027, 12, 28), date(2028, 1, 4), 8))

    def test_other_words_are_unchanged(self):
        self.assertEqual(AR.resolve_dates("今週末のおすすめ", at(2026, 12, 16, 10))[0], [[date(2026, 12, 19), date(2026, 12, 20)]])
        self.assertEqual(AR.resolve_dates("2月の週末、梅を見たい", at(2026, 12, 16, 10))[0], [[date(2027, 2, 13), date(2027, 2, 14)]])


class DatedSpeciesSubject(unittest.TestCase):
    """#1: 日付つきの種の質問の候補にも対象を入れる。"""

    def test_swan_and_ume(self):
        with _Env():
            for q, want in (("今週末、ハクチョウが見られる場所は?", "birds"), ("2月の週末、梅を見たい", "flowers")):
                d = GB.build(q, now=NOW)
                self.assertEqual(d["route"], "species_dated")
                got = [r["subject"] for r in d["candidates"]]
                self.assertTrue(got)
                self.assertTrue(set(got) <= set(SUBJECTS), (q, got))
                self.assertIn(want, got)


class PlaceRegions(unittest.TestCase):
    """#7: 現況の記録の名前だけにある場所の都県・市区町村。"""

    def test_hakone_places_have_a_region(self):
        from ikimonobiyori import guide_materials as GM
        for n in ("宮ノ下", "旧街道 甘酒茶屋付近", "旧街道甘酒茶屋付近"):
            i = GM.place_info(n)
            self.assertEqual((i["prefecture"], i["city"]), ("神奈川県", "箱根町"), n)
            self.assertIsNone(i.get("point"))
            self.assertEqual(GB._group_of(i["prefecture"], GB.cfg()), "東京・神奈川")

    def test_record_without_prefecture_gets_the_group(self):
        from ikimonobiyori import observations as O
        rec = {"subject": "autumn_leaves", "name": "宮ノ下", "kind": "紅葉", "state": "また来年", "state_date": "2026-12-14",
               "url": "https://www.hakone.or.jp/1804", "publisher": "箱根町観光協会", "source_class": "official"}
        with _Env():
            O.record([rec], now=NOW - timedelta(hours=1))
            d = GB.build("年末年始のおすすめを教えて", now=NOW)
        r = next(x for x in d["candidates"] if x["name"] == "宮ノ下")
        self.assertEqual((r["prefecture"], r["city"], r["group"]), ("神奈川県", "箱根町", "東京・神奈川"))

    def test_every_row_has_a_source(self):
        from ikimonobiyori import yamlcache
        from ikimonobiyori.paths import DATA_FILES_DIR
        for e in yamlcache.load(DATA_FILES_DIR / "ask" / "place_regions.yaml")["places"]:
            self.assertTrue(all(e.get(k) for k in ("name", "prefecture", "city", "source")), e)
            self.assertIn("https://", e["source"])


class SearchedByHeading(unittest.TestCase):
    """#8: 資料の節「調べる」の見出しの名前でも、調べた印を閉じる。"""

    def test_heading_name_closes_the_target(self):
        from ikimonobiyori import current_status as CS
        with _Env():
            doc = GB.build("冬桜はいつ見られる?", now=NOW)
            GB.save(doc)
            t = next(x for x in doc["research"]["targets"] if x.get("kind") == "open_breadth")
            heading = f"{t['where']}の{t['what']}"
            self.assertIn(f"- {heading}: ", GB.render_md(doc))
            self.assertEqual(CS.target_place(doc["id"], t["where"]), t["where"])
            self.assertEqual(CS.target_place(doc["id"], "別の場所(作り物)"), "別の場所(作り物)")
            row = CS.note_searched(doc["id"], heading, found=False, reason="試験", now=NOW + timedelta(minutes=5))
            self.assertEqual(row["place"], t["where"])
            self.assertIn(t["where"], CS.searched_by_brief(doc["id"]))
            again = GB.build("冬桜はいつ見られる?", now=NOW + timedelta(minutes=10))
            self.assertFalse([x for x in again["research"]["targets"] if x.get("kind") == "open_breadth"])


class SeasonByPlace(unittest.TestCase):
    """#10: 「今は例年の時期」を、名所ごとの時期で判断する。"""
    A = [{"name": "試験の丘(作り物)", "start": "11-11", "end": "12-20"}, {"name": "試験の丘(作り物)", "start": "04-01", "end": "04-20"}]
    B = [{"name": "試験の湖(作り物)", "start": "10-21", "end": "12-10"}]

    def line(self, day, rows):
        from ikimonobiyori import season_place as SP
        t = SP.cfg()["text"]
        got = SP.season_line(day, rows, t)
        if got:
            self.assertTrue(SP.is_season_line(got, t))
        return got

    def test_past_and_coming_places_are_named(self):
        got = self.line(date(2026, 12, 16), self.A + self.B)
        self.assertTrue(got.startswith("試験の丘(作り物)は、今は例年の時期にあたります。試験の湖(作り物)は、例年の時期は過ぎました。"), got)
        got = self.line(date(2026, 10, 25), self.A + self.B)
        self.assertTrue(got.startswith("試験の湖(作り物)は、今は例年の時期にあたります。試験の丘(作り物)は、例年の時期はこれからです。"), got)

    def test_all_in_season_or_none(self):
        self.assertTrue(self.line(date(2026, 12, 5), self.A + self.B).startswith("今は例年の時期にあたります。"))
        self.assertIsNone(self.line(date(2026, 8, 1), self.A + self.B))

    def test_many_names_are_shortened(self):
        rows = [{"name": f"試験{i}", "start": "12-01", "end": "12-31"} for i in range(5)] + self.B
        self.assertIn("試験0・試験1・試験2など5か所は、今は", self.line(date(2026, 12, 16), rows))

    def test_february_29(self):
        rows = [{"name": "試験の梅(作り物)", "start": "02-01", "end": "02-29"}] + self.B
        self.assertIn("試験の梅(作り物)は、例年の時期はこれからです。", self.line(date(2026, 12, 1), rows))

    def test_winter_cherry_brief(self):
        with _Env():
            d = GB.build("冬桜はいつ見られる?", now=NOW)
        txt = [f["content"] for f in d["facts"] if "今は例年の時期" in f["content"]]
        self.assertEqual(len(txt), 1)
        self.assertIn("桜山公園は、今は例年の時期にあたります。城峯公園は、例年の時期は過ぎました。", txt[0])


if __name__ == "__main__":
    unittest.main()
