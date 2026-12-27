"""2026-12-27 の動作確認で見つかった点の直し(本人の指示書 biyori-fixes 第1部)。通信なし。
1-1 対象の日より後に始まる行事 / 1-2 「今年の裏づけがある場所」の見出しと札 / 1-3 月で変わる休みの決まり"""
import unittest
from datetime import date, timedelta

import helpers  # noqa: F401  (通信の禁止と一時フォルダ)
from ikimonobiyori import closed_dates as CD, closures as C, event_starts as ES, guide_brief as GB, observations as O, page_tiers as PT, radar as RD, year_end_open as YE

YADORIKI = {"name": "寄ロウバイ園", "subject": "flowers", "place_id": "ikimonobiyori:hana-0048", "prefecture": "神奈川県", "page_tier": "typical"}
ATAMI = {"name": "熱海梅園", "subject": "flowers", "place_id": "ikimonobiyori:hana-0049", "prefecture": "静岡県", "page_tier": "typical"}


class _Facts:
    def __init__(self):
        self.rows = []

    def add(self, kind, content, **k):
        self.rows.append({"id": f"F{len(self.rows) + 1:03d}", "kind": kind, "content": content, **k})
        return self.rows[-1]


def _doc(first, last, *cands):
    return {"now": "2026-12-27T09:00:00+09:00", "dates": {"today": "2026-12-27", "periods": [[first, last]]}, "candidates": [dict(x) for x in cands], "facts": []}


def _starts(first, last, *cands):
    d, F = _doc(first, last, *cands), _Facts()
    ES.add_block(d, F)
    return d, F


class EventStarts(unittest.TestCase):
    """1-1 始まる前の行事の、始まる日を場所の行に書く。"""

    def test_before_the_festival(self):
        d, F = _starts("2027-01-02", "2027-01-03", YADORIKI, ATAMI)
        self.assertEqual({x["name"]: x["text"] for x in d["event_starts"]},
                         {"寄ロウバイ園": "第15回寄ロウバイまつりは1月16日からです。", "熱海梅園": "第83回熱海梅園梅まつりは1月9日からです。"})
        self.assertEqual([f["kind"] for f in F.rows], ["event", "event"])                     # 出典に出せるように、事実も入る
        self.assertEqual(GB.values(F.rows[0]["content"])["dates"], GB.values("2027-01-16・2027-02-14")["dates"])

    def test_not_during_or_after_the_festival_and_not_far_before(self):
        for a, b in (("2027-01-16", "2027-01-17"), ("2027-02-13", "2027-02-14"), ("2027-02-20", "2027-02-21"), ("2026-12-05", "2026-12-06")):
            self.assertNotIn("event_starts", _starts(a, b, YADORIKI)[0], a)
        self.assertIn("event_starts", _starts("2027-01-15", "2027-01-16", YADORIKI)[0])          # 最初の日はまだ始まっていない

    def test_only_places_on_the_page_and_the_right_subject(self):
        self.assertNotIn("event_starts", _starts("2027-01-02", "2027-01-03", {**YADORIKI, "page_tier": "hidden"})[0])
        self.assertEqual(ES.upcoming({**YADORIKI, "subject": "birds"}, date(2027, 1, 2)), [])

    def test_the_line_of_the_answer(self):
        d, _F = _starts("2027-01-02", "2027-01-03", YADORIKI)
        text = "- **寄ロウバイ園**(神奈川県松田町) — 例年は1月上旬から2月下旬が見頃です。\n\n## 注意\n\n- **寄ロウバイ園**は山あいです。"
        out, ids = ES.add_notes(text, d)
        self.assertEqual(out.split("\n")[0], "- **寄ロウバイ園**(神奈川県松田町) — 例年は1月上旬から2月下旬が見頃です。第15回寄ロウバイまつりは1月16日からです。")
        self.assertEqual(out.count("まつり"), 1)                                             # 「注意」の行には付けない
        self.assertEqual(ids, ["F001"])
        self.assertEqual(ES.without_notes(out.split("\n")[0], d), text.split("\n")[0])
        for said in ("まつりは1月16日からで、まだ始まっていません。", "まつりは1/16から。"):
            self.assertEqual(ES.add_notes("- **寄ロウバイ園** — " + said, d), ("- **寄ロウバイ園** — " + said, []))
        self.assertEqual(ES.add_notes(text, {}), (text, []))

    def test_no_fee_or_entry_in_the_note(self):
        d, _F = _starts("2027-01-02", "2027-01-03", YADORIKI)
        self.assertNotRegex(d["event_starts"][0]["text"], "円|入園|開園|入れ")

    def test_one_day_event(self):
        self.assertEqual(ES.note({"name": "試験の会", "start": "2027-01-10", "end": "2027-01-10"}), "試験の会は1月10日です。")


def _brief(tiers, facts=()):
    """名前 → 段 の組から、段の計画を作れるだけの資料。"""
    cands = [{"name": n, "subject": "flowers", "page_tier": t, "place_id": f"ikimonobiyori:t-{i}", "lat": 35.5, "lon": 139.5} for i, (n, t) in enumerate(tiers.items())]
    return {**_doc("2027-01-16", "2027-01-17"), "candidates": cands, "facts": list(facts),
            "page_tiers": {"max_places": 8, "max_species": 4, "shown": [], "more": [], "hidden": [], "notices": [], "status": {}}}


class Heading(unittest.TestCase):
    """1-2 上の段の見出しと札。"""
    L = PT.policy()["labels"]

    def plan(self, tiers, facts=(), names=None):
        names = names or list(tiers)
        return PT.page_plan(_brief(tiers, facts), "\n".join(f"- **{n}** — 例年は1月が見頃です。" for n in names), names)

    def test_all_this_year(self):
        p = self.plan({"甲の庭": "this_year", "乙の庭": "this_year"})
        self.assertEqual((p["this_year_head"], p["typical_names"]), ("今年の裏づけがある場所", []))

    def test_some_this_year(self):
        p = self.plan({"甲の庭": "this_year", "乙の庭": "typical"})
        self.assertEqual((p["this_year_head"], p["typical_names"]), ("今年の裏づけがある場所", ["乙の庭"]))

    def test_none_this_year(self):
        p = self.plan({"甲の庭": "typical", "乙の庭": "typical"})
        self.assertEqual((p["this_year_head"], p["typical_names"]), (self.L["this_year_none"], ["甲の庭", "乙の庭"]))
        self.assertNotIn("裏づけ", p["this_year_head"])

    def test_a_place_that_is_not_a_candidate(self):
        """候補に無い場所: 今年の様子の記録があれば札なし、無い・古い・休園のお知らせだけなら札。"""
        f = {"id": "F001", "kind": "current", "place": "丙の庭", "observed": "2027-01-10", "content": "丙の庭: 三分咲き(1/10時点)", "fields": {"state": "三分咲き"}}
        t = {"甲の庭": "this_year"}
        for facts, want in (([f], []), ([], ["丙の庭"]), ([{**f, "observed": "2026-12-01"}], ["丙の庭"]), ([{**f, "fields": {"state": "状態不明"}}], ["丙の庭"])):
            self.assertEqual(self.plan(t, facts, ["甲の庭", "丙の庭"])["typical_names"], want)

    def test_the_radar_mark_of_an_unconfirmed_place_is_small(self):
        """凡例「大きいマークは今年の裏づけがある場所」と食い違わない(上の段でも、未確認の場所は小さいマーク)。"""
        p = self.plan({"甲の庭": "this_year", "乙の庭": "typical"})
        self.assertEqual({u["name"]: u["tier"] for u in p["upper"]}, {"甲の庭": "this_year", "乙の庭": "typical"})
        self.assertIn("大きいマークは今年の裏づけがある場所、小さいマークは例年の目安の場所", RD.FIXED["legend"])


KANA = {"name": "花菜ガーデン", "prefecture": "神奈川県", "place_id": "ikimonobiyori:obs-hana-0003", "subject": "flowers"}


class MonthlyClosedDays(unittest.TestCase):
    """1-3 月で変わる休みの決まり(花菜ガーデン)。"""

    def setUp(self):
        self.cl = PT.closed_rule(KANA, PT.policy())

    def closed(self, y, m, d):
        return C.evaluate_rule(self.cl, date(y, m, d))["closed"]

    def test_winter_wednesdays(self):
        self.assertEqual([d for d in range(5, 32) if self.closed(2027, 1, d)], [6, 13, 20, 27])
        self.assertEqual(C.evaluate_rule(self.cl, date(2027, 1, 13))["text"], "12〜2月の毎週水曜日(祝日の場合は翌日)")

    def test_a_holiday_wednesday_moves_to_the_next_day(self):
        self.assertTrue(C.is_holiday(date(2026, 2, 11)) and date(2026, 2, 11).weekday() == 2)
        self.assertEqual((self.closed(2026, 2, 11), self.closed(2026, 2, 12)), (False, True))

    def test_spring_is_always_open_and_summer_is_unknown(self):
        self.assertIs(self.closed(2027, 4, 7), False)
        self.assertIs(self.closed(2027, 7, 7), None)
        self.assertIs(self.closed(2027, 7, 10), None)                                         # 土曜でも、書いていない月は無休と言わない

    def test_the_new_year_holidays_stay_as_they_were(self):
        got = [self.closed(2026, 12, 27), *(C.evaluate_rule(self.cl, date(2026, 12, 28) + timedelta(days=i))["closed"] for i in range(8)), self.closed(2027, 1, 5)]
        self.assertEqual(got, [False] + [True] * 8 + [False])
        self.assertEqual(PT.closed_days(KANA, [], date(2027, 1, 2), date(2027, 1, 3), PT.policy()),
                         {"until": "2026-12-27", "text": "1/2・1/3は休みです(公式の休園日の案内)", "fact": None})

    def test_the_page_tier_and_the_reason(self):
        P = PT.policy()
        got = PT.closed_days(KANA, [], date(2027, 1, 13), date(2027, 1, 13), P)
        self.assertEqual((got["until"], got["rule"]), ("2027-01-12", "12〜2月の毎週水曜日(祝日の場合は翌日)"))
        self.assertIsNone(PT.closed_days(KANA, [], date(2027, 1, 13), date(2027, 1, 14), P))         # 1 日でも開いていれば外さない
        self.assertIsNone(PT.closed_days(KANA, [], date(2027, 7, 7), date(2027, 7, 7), P))
        self.assertTrue(O.closed_on({"name": "花菜ガーデン", "closed": self.cl}, [date(2027, 1, 13)])[0]["closed"])

    def test_year_end_check_and_expired_list_still_read_it(self):
        ck = YE.Checker([date(2027, 1, 2), date(2027, 1, 3)])
        self.assertEqual(ck.status("花菜ガーデン", "神奈川県")["status"], "closed")
        self.assertIn("花菜ガーデン", [r["name"] for r in CD.expired(date(2027, 1, 5))])

    def test_a_rule_without_months_is_unchanged(self):
        for text in ("毎週月曜日(祝日の場合は翌日)", "2026年12月28日～2027年1月4日", "当面の間休止", "年末年始"):
            for i in range(0, 400, 7):
                d = date(2026, 12, 1) + timedelta(days=i)
                self.assertEqual(C.evaluate_rule({"text": text}, d), C.evaluate(text, d))
            self.assertEqual(C.describe({"text": text}), text)
        self.assertEqual(C.describe(self.cl), "12〜2月の毎週水曜日(祝日の場合は翌日)、2026年12月28日～2027年1月4日(3〜6月・9〜11月は無休)")


if __name__ == "__main__":
    unittest.main()
