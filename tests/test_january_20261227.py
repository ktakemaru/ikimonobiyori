"""2026-12-27 の指示書(auto-20261227)第1部: 1 月の行き先に効く直し。"""
import tempfile
import unittest
from datetime import date, datetime

import nonet  # noqa: F401
from ikimonobiyori import chance as CH, closures as C, festivals as FE, guide_answer_page as GA, guide_brief as GB, observations as O, page_tiers as PT, radar as RD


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

    def test_the_first_day_can_be_checked(self):
        """祭りの前の日の資料にも載る文。初日も終わりの日も、照合が日付として読める。"""
        import yaml
        rows = yaml.safe_load((GB.DATA_FILES_DIR / "observations" / "practical.yaml").read_text(encoding="utf-8"))["items"]
        t = next(r["text"] for r in rows if "寄ロウバイまつり" in str(r.get("text")))
        self.assertEqual(sorted(GB.values(t)["dates"]), ["1/16", "2/14"])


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


def _row(**k):
    return {"rank": 1, "subject": "flowers", "basis": "current", "name": "試験公園", "prefecture": "東京都", "city": "立川市", "distance_km": 33, "score": 1.9,
            "chosen": True, "outlook": "見頃に向かう見込み", "phrase": None, "reasons": [], "page_tier": "this_year", **k}


class Wording(unittest.TestCase):
    """1-4 文と段の食い違い(文だけ)。"""

    def test_chosen_but_hidden(self):
        got = GB._cand_md(_row(page_tier="hidden", page_tier_why="unknown"))
        self.assertNotIn("選んだ", got)
        self.assertIn("出さない場所: 今の見込みが分からない", got)
        self.assertIn("・選んだ)", GB._cand_md(_row()))
        self.assertIn("・選んだ)", GB._cand_md(_row(page_tier=None)))

    def test_too_early_outlook_with_a_record_of_this_year(self):
        r = _row(outlook="見頃はまだ先の見込み", phrase="見頃はまだ先の可能性があります", current_state="状態不明")
        got = GB._cand_md(r)
        self.assertNotIn("見頃はまだ先", got)
        self.assertIn("今年の記録を見る", got)
        self.assertEqual(r["outlook"], "見頃はまだ先の見込み")                  # 資料の値は変えない
        self.assertIn("見頃はまだ先の見込み", GB._cand_md({**r, "current_state": "見頃前"}))
        self.assertIn("見頃はまだ先の見込み", GB._cand_md({**r, "page_tier": "hidden", "page_tier_why": "stale"}))

    def test_the_same_festival_is_one_line(self):
        a = {"name": "第83回熱海梅園梅まつり", "start": "2027-01-09", "end": "2027-03-07", "publisher": None}
        b = {"name": "第83回熱海梅園梅まつり(2027)", "start": "2027-01-09", "end": "2027-03-07", "publisher": "熱海市観光協会"}
        self.assertEqual(GB._one_per_event([a, b]), [b])
        c = {"name": "下田温泉水仙まつり(2026〜2027年)", "start": "2026-12-20", "end": "2027-01-31", "publisher": "下田市観光協会"}
        d = {"name": "第61回下田温泉水仙まつり", "start": "2026-12-20", "end": "2027-01-31", "publisher": "一般社団法人下田市観光協会"}
        self.assertEqual(GB._one_per_event([c, d]), [d])
        for other in ({**b, "end": "2027-03-08"}, {**b, "name": "熱海梅園もみじまつり"}, {**b, "name": "熱海梅園梅まつり(夜間)"}):
            self.assertEqual(GB._one_per_event([a, other]), [a, other])       # 期間・名前が違えば、別の行事のまま

    def test_a_closed_place_is_not_named_as_a_conditional_sight(self):
        def places(day):
            F = GB._Facts(GB.cfg(), set())
            cond = {"route": "plan", "subjects": ["flowers"], "periods": [[day]]}
            got = CH.add(F, "おすすめは?", cond, [], datetime.fromisoformat("2026-12-14T09:00:00+09:00"), {"IKIMONOBIYORI_DATA_DIR": self.dir}, GB.cfg())
            return got[0]["places"]
        self.assertIn("神奈川県自然環境保全センター", places("2026-12-20"))       # 日曜
        self.assertNotIn("神奈川県自然環境保全センター", places("2026-12-21"))    # 月曜(休み)。年末年始の外でも
        self.assertIn("高尾山", places("2026-12-21"))

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = t.name


class SmallLooks(unittest.TestCase):
    """1-6 見え方の小さな直し。"""

    LONG = "第16回お年玉企画! オリジナルポストカードプレゼントと新春の野鳥観察会のお知らせ"

    def _radar(self, name):
        ev = {"name": name, "subject": "events", "tier": "this_year", "lat": 35.98, "lon": 139.5, "state": "", "key": "event:x"}
        far = {"name": "試験公園", "subject": "flowers", "tier": "this_year", "lat": 35.0, "lon": 139.0, "state": "", "key": "name:試験公園"}
        return RD.build([ev, far], {"name": "東京", "lat": 35.681, "lon": 139.767}, {"rings": []})[0]

    def test_a_long_event_name_is_cut_on_the_map_only(self):
        got = self._radar(self.LONG)
        self.assertIn(">" + self.LONG[:10] + "…</text>", got)
        self.assertIn('data-n="' + self.LONG + '"', got)                       # 押したときは全部の名前
        self.assertEqual(RD.check(got, {}), [])                                # 切った名前の数字は、名前の数字として通る
        self.assertTrue(RD.check(got.replace(self.LONG[:10] + "…", "第17回お年玉企画…"), {}))
        self.assertIn(">定例自然かんさつ会</text>", self._radar("定例自然かんさつ会"))

    def test_unknown_distance_goes_last_and_keeps_the_order(self):
        rows = {"遠い湖": {"distance_km": None, "distance_text": "距離は未計算"}, "近い郷": {"distance_km": 40, "distance_text": "直線で約40km"}, "別の湖": {},
                "公園": {"distance_km": None, "distance_text": "東京湾の向こう側(距離の数字は書かない)"}}
        self.assertEqual(PT._far_last(["遠い湖", "近い郷", "別の湖", "公園"], rows), ["近い郷", "公園", "遠い湖", "別の湖"])

    def test_species_of_the_mark_include_the_ones_pictured_elsewhere(self):
        it = {"species": [{"name": "イロハモミジ"}], "again": [{"name": "ソシンロウバイ"}], "hit_order": ["ソシンロウバイ", "イロハモミジ"]}
        self.assertEqual(GA._in_text_order(it), ["ソシンロウバイ", "イロハモミジ"])
        self.assertEqual(GA._in_text_order({"species": [{"name": "ウメ"}]}), ["ウメ"])
