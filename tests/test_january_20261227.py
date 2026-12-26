"""2026-12-27 の指示書(auto-20261227)第1部: 1 月の行き先に効く直し。"""
import unittest
from datetime import date

import nonet  # noqa: F401
from ikimonobiyori import closures as C, festivals as FE, observations as O, page_tiers as PT


def _cand(name, subject="flowers"):
    return next(c for c in O.all_candidates(subject) if c["name"] == name)


class Yadoriki(unittest.TestCase):
    """1-1 寄ロウバイまつり。"""

    def test_the_2027_festival_is_on_the_place(self):
        ev = _cand("寄ロウバイ園")["events"]
        self.assertEqual([(e["name"], e["start"], e["end"]) for e in ev], [("第15回寄ロウバイまつり", "2027-01-16", "2027-02-14")])

    def test_hours_and_fee_are_written_until_the_last_day(self):
        got = " ".join(x["text"] for x in FE.practical_for("hana-0048", date(2027, 1, 10)))
        self.assertIn("9:00〜16:00", got)
        self.assertIn("500円", got)
        self.assertEqual(FE.practical_for("hana-0048", date(2027, 2, 15)), [])


HOLIDAY_WEEKENDS = [date(2027, 1, d) for d in (9, 10, 11, 16, 17, 23, 24)]


def _rule(name, prefecture, place_id=None):
    return PT.closed_rule({"name": name, "prefecture": prefecture, "place_id": place_id}, PT.policy())["text"]


class ClosedDays(unittest.TestCase):
    """1-2 1 月の週末に効く休園日。"""

    def test_closed_over_the_new_year_and_open_on_the_january_weekends(self):
        for name, pref in (("花菜ガーデン", "神奈川県"), ("府中市郷土の森博物館", "東京都")):
            t = _rule(name, pref)
            self.assertTrue(all(C.evaluate(t, d)["closed"] for d in (date(2026, 12, 28), date(2027, 1, 2), date(2027, 1, 4))), name)
            self.assertFalse(any(C.evaluate(t, d)["closed"] for d in HOLIDAY_WEEKENDS), name)

    def test_national_parks_close_in_the_third_week_only(self):
        for name, pref, first in (("国営昭和記念公園", "東京都", 18), ("国営武蔵丘陵森林公園", "埼玉県", 19)):
            t = _rule(name, pref)
            got = [d for d in range(2, 32) if C.evaluate(t, date(2027, 1, d))["closed"]]
            self.assertEqual(got, list(range(first, 23)), name)


class Suspended(unittest.TestCase):
    """1-3 終わりの日の無い休み(「当面の間休止」)。"""

    R = {"name": "生田緑地ばら苑", "prefecture": "神奈川県", "subject": "flowers", "outlook": "見頃中の見込み"}

    def test_every_day_is_closed(self):
        for t in ("当面の間休止", "周辺地域の再整備の関係により、当面の間休止", "当面の間、閉苑となります"):
            self.assertIs(C.evaluate(t, date(2027, 5, 15))["closed"], True, t)
        self.assertIsNone(C.evaluate("当面の間、9時に開園", date(2027, 5, 15))["closed"])

    def test_hidden_with_the_reason_in_season_even_for_a_long_period(self):
        t, why, closed = PT.tier_of(dict(self.R), [], date(2027, 5, 15), PT.policy(), [], date(2027, 6, 20))
        self.assertEqual((t, why), ("hidden", "closed"))
        self.assertIn("当面の間休止", closed["text"])

    def test_no_notice_when_it_is_out_of_season_anyway(self):
        t, why, closed = PT.tier_of(dict(self.R, outlook="見頃を過ぎている見込み"), [], date(2027, 1, 9), PT.policy(), [])
        self.assertEqual((t, why, closed), ("hidden", "past", None))

    def test_the_named_place_is_found(self):
        P = PT.policy()
        self.assertEqual([x["name"] for x in PT.suspended_named("5/15の生田緑地ばら苑のバラは見頃?", date(2027, 5, 15), P)], ["生田緑地ばら苑"])
        self.assertEqual(PT.suspended_named("5/15のバラのおすすめは?", date(2027, 5, 15), P), [])

    def test_one_candidate_with_the_same_catalog_place(self):
        got = [c for c in O.all_candidates("flowers") if "生田緑地ばら苑" in c["name"]]
        self.assertEqual([(c["catalog_ref"], c["flower_kinds"]) for c in got], [("hana-0034", ["秋バラ"])])


class Toi(unittest.TestCase):
    """1-5 土肥桜の位置(松原公園)。"""

    def test_the_place_has_a_point_near_the_park(self):
        p = _cand("土肥桜(土肥松原公園ほか)")["point"]
        self.assertAlmostEqual(p["lat"], 34.9107, delta=0.006)
        self.assertAlmostEqual(p["lon"], 138.7904, delta=0.006)
