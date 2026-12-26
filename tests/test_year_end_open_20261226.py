"""年末年始の開園の照らし(本人の指示 2026-12-26)。場所はすべて合成。通信しない。"""
import copy
import unittest
from datetime import date, datetime
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)
from ikimonobiyori import chance as CH, current_status as CS, guide_brief as GB, guide_verify as GV, page_tiers as PT, year_end_open as YE

NOW = datetime.fromisoformat("2026-12-26T12:00:00+09:00")
DAYS = [date(2027, 1, 2), date(2027, 1, 3)]
ON = "2026-12-26"


def rule(name, text, kind="closed", **k):
    return {"kind": kind, "name": name, "prefecture": "試験県", "text": text, "url": "https://example.org/n", "publisher": "試験公園", "checked_on": ON, **k}


def checker(*rules, days=DAYS):
    with mock.patch.object(YE.Checker, "_data_rules", return_value=list(rules)), mock.patch.object(YE.Checker, "_record_rules", return_value=[]):
        return YE.Checker(days)


def doc(a, b):
    return {"now": NOW.isoformat(), "dates": {"today": NOW.date().isoformat(), "periods": [[a, b]]}}


class Days(unittest.TestCase):
    def test_only_when_the_days_touch_new_year(self):
        self.assertEqual(YE.target_days(doc("2027-01-02", "2027-01-03")), DAYS)
        self.assertEqual(len(YE.target_days(doc("2026-12-27", "2026-12-28"))), 2)
        self.assertEqual(YE.target_days(doc("2027-01-09", "2027-01-10")), [])
        self.assertEqual(YE.target_days(doc("2026-12-26", "2026-12-27")), [])

    def test_season_runs_across_the_year(self):
        s = YE.season(DAYS)
        self.assertEqual((s[0], s[-1]), (date(2026, 12, 28), date(2027, 1, 4)))


class Status(unittest.TestCase):
    def st(self, *rules, name="甲公園", part=None, days=DAYS):
        return checker(*rules, days=days).status(name, "試験県", part)["status"]

    def test_closed_open_partial_unconfirmed(self):
        self.assertEqual(self.st(rule("甲公園", "2026年12月29日～2027年1月3日")), "closed")
        self.assertEqual(self.st(rule("甲公園", "12月31日～1月1日")), "open")                 # 年末年始の休みが書いてあり、その日が入っていない
        self.assertEqual(self.st(rule("甲公園", "12月29日～1月2日")), "partial")
        self.assertEqual(self.st(), "unconfirmed")
        self.assertEqual(self.st(rule("甲公園", "毎週月曜")), "unconfirmed")                   # 曜日の決まりだけでは、開いていると言わない
        self.assertEqual(self.st(rule("甲公園", "2027年1月2日～2027年1月3日", kind="open")), "open")
        self.assertEqual(self.st(rule("甲公園", "2027年1月2日～2027年1月2日", kind="open")), "unconfirmed")   # 1 日しか書いていない

    def test_old_check_does_not_confirm_an_opening(self):
        self.assertEqual(self.st(rule("甲公園", "12月31日～1月1日", checked_on="2025-12-26")), "unconfirmed")
        self.assertEqual(self.st(rule("甲公園", "2025年12月29日～2026年1月3日")), "unconfirmed")     # 去年の期間だけ

    def test_building_only_closure_keeps_the_place(self):
        r = rule("甲公園", "甲センターは2026年12月29日～2027年1月3日休館", facility="甲センター")
        self.assertEqual(self.st(r), "unconfirmed")
        self.assertEqual(self.st({**r, "open_note": "公園は常時開園です"}), "open")

    def test_part_closure_is_only_for_that_part(self):
        r = rule("甲公園", "観察園は2026年12月28日～2027年1月4日", part="観察園")
        self.assertEqual(self.st(r), "unconfirmed")
        self.assertEqual(self.st(r, part="観察園"), "closed")

    def test_names(self):
        r = rule("甲公園", "2026年12月29日～2027年1月3日")
        self.assertEqual(self.st(r, name="甲公園(日本庭園)"), "closed")
        self.assertEqual(self.st(r, name="甲公園前広場"), "unconfirmed")
        self.assertEqual(checker(r).status("甲公園", "別の県")["status"], "unconfirmed")

    def test_closed_wins_over_open(self):
        self.assertEqual(self.st(rule("甲公園", "2027年1月2日～2027年1月3日", kind="open"), rule("甲公園", "2026年12月29日～2027年1月3日")), "closed")

    def test_closed_record_is_remembered_once(self):
        ck = checker(rule("甲公園", "2026年12月29日～2027年1月3日"))
        rec = {"_name": "甲公園", "_pref": "試験県", "part": "ハーブ園"}                      # 園の一部の記録でも、園が休みなら使わない
        self.assertTrue(ck.closed_record(rec))
        self.assertTrue(ck.closed_record({**rec, "part": "つばき園"}))
        self.assertEqual([x["name"] for x in ck.dropped], ["甲公園"])


def brief(*places, facts=()):
    return {**doc("2027-01-02", "2027-01-03"), "facts": list(facts), "year_end": {"days": ["2027-01-02", "2027-01-03"], "places": list(places)}}


def place(name, status, text=None, part=None, fact="F009"):
    return {"name": name, "status": status, "text": text, "part": part, "fact": fact}


class Answer(unittest.TestCase):
    B = brief(place("甲公園", "open", "12月31日～1月1日"), place("乙公園", "unconfirmed"), place("丙公園", "partial", "12月29日～1月2日"),
              place("丁公園", "closed", "2026年12月29日～2027年1月3日"), place("戊公園", "closed", "観察園は2026年12月28日～2027年1月4日", part="観察園"),
              facts=[{"id": "F001", "kind": "current", "place": "戊公園", "closed_days": True}, {"id": "F002", "kind": "current", "place": "戊公園"}])

    def test_notes_are_added_to_place_lines_only(self):
        t = "導入です。\n\n## 花\n\n- **甲公園**(近い) — 咲いています。\n- **乙公園** — 咲いています\n1. **丙公園** — 咲いています。\n- **知らない公園** — 名所です。\n\n## 注意\n\n- **乙公園**は混みます。"
        got = YE.add_notes(t, self.B).split("\n")
        self.assertEqual(got[4], "- **甲公園**(近い) — 咲いています。")
        self.assertEqual(got[5], "- **乙公園** — 咲いています。年末年始の開園は未確認です。")
        self.assertIn("休みの日があります(12月29日～1月2日)", got[6])
        self.assertTrue(got[7].endswith("年末年始の開園は未確認です。"))
        self.assertEqual(got[-1], "- **乙公園**は混みます。")
        self.assertEqual(YE.add_notes("\n".join(got), self.B), "\n".join(got))                    # 2 回目は足さない
        self.assertEqual(YE.without_notes(got[5]), "- **乙公園** — 咲いています。")

    def test_nothing_outside_new_year(self):
        t = "- **乙公園** — 咲いています。"
        self.assertEqual(YE.add_notes(t, {"dates": {}}), t)
        self.assertEqual(YE.md_lines({}), [])
        self.assertEqual(YE.more_note({}, ["乙公園"]), "")

    def errs(self, line, ids=()):
        parsed = {"body": ["## 花", line, "## 注意", "- **丁公園**は休みです。"]}
        return [e["code"] for e in YE.errors(parsed, [{"line": 2, "ids": list(ids), "clean": line}], self.B, GB.cfg(), GV._err)]

    def test_closed_place_in_a_recommendation_is_an_error(self):
        self.assertEqual(self.errs("- **丁公園** — 開花中です。"), ["year_end_closed"])
        self.assertEqual(self.errs("- **戊公園** — 観察園で咲いています。", ["F001"]), ["year_end_closed"])
        self.assertEqual(self.errs("- **戊公園** — 広場で咲いています。", ["F002"]), [])
        self.assertEqual(self.errs("- **甲公園** — 咲いています。"), [])

    def test_page_notices_and_more(self):
        got = YE.page_notices(self.B, "丁公園は休みです")
        self.assertEqual(len(got), 1)
        self.assertIn("観察園は", got[0])
        self.assertEqual(YE.more_note(self.B, ["甲公園", "乙公園"]), "。このうち年末年始の開園が未確認の場所: 乙公園")
        self.assertEqual(YE.more_note(self.B, ["乙公園"]), "(年末年始の開園は、どこも未確認です)")
        self.assertEqual(YE.more_note(self.B, ["甲公園"]), "")


class Facts(unittest.TestCase):
    def test_closed_part_is_not_evidence(self):
        F = GB._Facts(GB.cfg(), set())
        f = F.add("current", "甲公園(観察園): 見頃(12/24時点、試験公園)", place="甲公園", source="試験公園", url="https://example.org/a", source_class="official",
                  observed="2026-12-24", extra={"state": "見頃", "state_norm": "見頃", "part": "観察園"})
        self.assertFalse(PT.notice_only(f))
        ck = checker(rule("甲公園", "観察園は2026年12月28日～2027年1月4日", part="観察園"))
        YE.mark_facts(F, [{"name": "甲公園", "prefecture": "試験県"}], ck)
        self.assertTrue(PT.notice_only(f))
        d = {**doc("2027-01-02", "2027-01-03"), "candidates": [], "facts": F.rows, "page_tiers": {}}
        YE.add_block(d, F, ck)
        self.assertEqual([(x["name"], x["part"], x["status"]) for x in d["year_end"]["places"]], [("甲公園", "観察園", "closed")])
        self.assertTrue(any(x["kind"] == "safety" and "観察園は" in x["content"] for x in F.rows))

    def test_record_form(self):
        rec = {"name": "甲公園", "prefecture": "試験県", "source_class": "official", "read_at": "2026-12-26T10:00:00+09:00", "url": "https://example.org/a", "publisher": "試験公園"}
        from ikimonobiyori import observations as O
        for notice, want in (("年末年始の開園: 2027年1月2日～2027年1月3日", "open"), ("年末年始の休園: 2026年12月29日～2027年1月3日", "closed"), ("年末年始も開いていると思います", "unconfirmed")):
            with mock.patch.object(YE.Checker, "_data_rules", return_value=[]), \
                    mock.patch.object(O, "read_records", side_effect=lambda sj, *a, **k: [{**rec, "notice": notice}] if sj == "flowers" else []):
                self.assertEqual(YE.Checker(DAYS).status("甲公園", "試験県")["status"], want, notice)

    def test_data_places_are_readable(self):
        with mock.patch.object(YE.Checker, "_record_rules", return_value=[]):
            ck = YE.Checker(DAYS)
        for r in ck.rules:
            self.assertTrue(r.get("text") and r.get("url") and r.get("checked_on"), r.get("name"))


def rec(name, state, day="2026-12-25", part=None):
    return {"_name": name, "_pref": "試験県", "_city": "甲市", "_sd": day, "subject": "flowers", "kind": "ツバキ", "state": state, "state_norm": "見頃", "part": part,
            "publisher": "試験公園", "url": "https://park.example.org/" + str(abs(hash((name, part))) % 1000), "source_class": "official", "read_at": day + "T10:00:00+09:00", "state_date": day}


class Wiring(unittest.TestCase):
    """資料・現象・照合のつなぎ目(前は、候補に無い場所に休みの照らしが働いていなかった)。"""
    COND = {"subjects": ["autumn_leaves", "flowers", "birds"], "route": "plan", "periods": [["2027-01-02", "2027-01-03"]], "origin": "東京"}

    def rules(self, *rules):
        for a, v in (("_data_rules", list(rules)), ("_record_rules", [])):
            p = mock.patch.object(YE.Checker, a, return_value=v)
            p.start()
            self.addCleanup(p.stop)

    def open_facts(self, cond=None):
        rows = [rec("甲公園", "ツバキが開花中", part="ハーブ園"), rec("甲公園", "ツバキが見頃", part="つばき園"), rec("乙公園", "ツバキが見頃", "2026-12-24")]
        c = copy.deepcopy(GB.cfg())
        c["current_status"]["open"]["max_known"]["value"] = 2                                  # 枠は 2 件: 休みの場所の 2 件が先にある
        F, cands = GB._Facts(c, set()), []
        with mock.patch.object(CS, "open_records", side_effect=lambda *a, older=False, **k: [] if older else [dict(r) for r in rows]):
            ob = CS.add_open_facts(F, "来週末のおすすめは?", cond or self.COND, cands, NOW, None, c)
        return F, cands, [k["name"] for k in ob["known"]]

    def test_part_records_of_a_closed_place_are_dropped_before_the_cap(self):
        self.rules(rule("甲公園", "2026年12月29日～2027年1月3日"))
        F, cands, known = self.open_facts()
        self.assertEqual(known, ["乙公園"])
        self.assertFalse([f for f in F.rows if f["place"] == "甲公園"])
        d = {**doc("2027-01-02", "2027-01-03"), "candidates": cands, "facts": F.rows}
        YE.add_block(d, F, F.year_end)
        self.assertIn(("甲公園", "closed"), [(x["name"], x["status"]) for x in d["year_end"]["places"]])
        self.assertTrue([f for f in F.rows if f["place"] == "甲公園" and f["kind"] == "safety"])     # 「注意」に印つきで書ける

    def test_other_days_do_not_change(self):
        self.rules(rule("甲公園", "2026年12月29日～2027年1月3日"))
        F, _c, known = self.open_facts({**self.COND, "periods": [["2027-01-09", "2027-01-10"]]})
        self.assertIsNone(F.year_end)
        self.assertEqual(known, ["甲公園", "乙公園"])                                            # 休みの照らしは働かない。花の枠は 1 つの場所に 1 件

    def test_caution_only_for_places_the_closing_took_away(self):
        """「注意」に書く休み: 園全体は、休みでなければ資料に載っていた場所。園の一部は、園が候補にある場所(本人の決定 2026-12-26)。"""
        self.rules(rule("甲公園", "2026年12月29日～2027年1月3日"), rule("丙公園", "温室は2026年12月28日～2027年1月4日", part="温室"),
                   rule("丁公園", "観察園は2026年12月28日～2027年1月4日", part="観察園"), rule("戊公園", "2026年12月29日～2027年1月3日"))
        now = [rec("甲公園", "ツバキが見頃"), rec("丙公園", "ランが開花中", part="温室"), rec("丁公園", "ツバキが見頃", part="観察園"), rec("乙公園", "ツバキが見頃")]
        old = [rec("戊公園", "ツバキが見頃", "2026-12-06")]
        c = GB.cfg()
        F, cands = GB._Facts(c, set()), [{"name": "丁公園", "subject": "flowers", "prefecture": "試験県"}]
        with mock.patch.object(CS, "open_records", side_effect=lambda *a, older=False, **k: [dict(r) for r in (old if older else now)]):
            CS.add_open_facts(F, "来週末のおすすめは?", self.COND, cands, NOW, None, c)
        d = {**doc("2027-01-02", "2027-01-03"), "candidates": cands, "facts": F.rows}
        YE.add_block(d, F, F.year_end)
        got = {x["name"]: x["caution"] for x in d["year_end"]["places"] if x["status"] == "closed"}
        self.assertEqual(got, {"甲公園": True, "丙公園": False, "丁公園": True, "戊公園": False})
        self.assertEqual(YE.no_caution(d), {"丙公園", "戊公園"})
        text = "\n".join(YE.page_notices(d, ""))
        self.assertTrue("甲公園" in text and "丁公園" in text and "丙公園" not in text and "戊公園" not in text)
        md = "\n".join(YE.md_lines(d))
        self.assertEqual(md.count("おすすめにも「## 注意」にも書かない"), 2)

    def test_closed_candidate_that_was_over_anyway_is_quiet(self):
        base = {"subject": "flowers", "page_tier": "hidden", "page_tier_why": "closed", "closed": {"text": "2026年12月29日～2027年1月3日", "fact": "F001"}, "prefecture": "試験県"}
        cands = [{**base, "name": "甲公園", "basis": "current", "current_state": "見頃", "current_date": "2026-12-24"}, {**base, "name": "乙公園", "outlook": PT.policy()["past_outlooks"][0]}]
        F = GB._Facts(GB.cfg(), set())
        d = {**doc("2027-01-02", "2027-01-03"), "candidates": cands, "facts": F.rows, "page_tiers": {}}
        YE.add_block(d, F, checker(rule("甲公園", "2026年12月29日～2027年1月3日"), rule("乙公園", "2026年12月29日～2027年1月3日")))
        self.assertEqual({x["name"]: x["caution"] for x in d["year_end"]["places"]}, {"甲公園": True, "乙公園": False})

    def test_closed_place_is_not_offered_for_the_ice_flower(self):
        def names(*rules):
            self.rules(*rules)
            c, cands = GB.cfg(), []
            with mock.patch.object(CS, "open_records", return_value=[]):
                blk = CH.add(GB._Facts(c, set()), "来週末のおすすめは?", self.COND, cands, NOW, None, c)
            return blk[0]["places"], [r["name"] for r in cands]
        self.assertIn("高尾山", names()[0])
        got, cands = names({**rule("高尾山", "2026年12月29日～2027年1月3日"), "prefecture": "東京都"})
        self.assertNotIn("高尾山", got)
        self.assertIn("高尾山", cands)                                                          # 候補には残り、段の側で「注意」に書く

    def test_two_notices_of_the_same_day_are_both_recorded(self):
        from ikimonobiyori import observations as O
        base = {"name": "甲公園", "prefecture": "試験県", "state": "", "state_date": "2026-12-25"}
        a = {**base, "notice": "園路の一部が通行止め"}
        b = {**base, "notice": "年末年始の休園: 2026年12月29日～2027年1月3日", "url": "https://example.org/b"}
        self.assertNotEqual(O.dup_key_text(a), O.dup_key_text(b))
        self.assertEqual(O.dup_key_text(b), O.dup_key_text(dict(b)))
        self.assertEqual(O.dup_key_text(a), O.dup_key_text(base))                               # ほかの記録の鍵は今までどおり


class Check(unittest.TestCase):
    """照合の入口(GV.check)から見る。資料は test_open_question の合成の資料。"""

    def setUp(self):
        import test_open_question as OQ
        self.case = OQ.OpenQuestion
        self.case.setUpClass()
        self.addCleanup(self.case.tearDownClass)
        self.name = "試験のさざんか園(作り物)"
        f = next(f for f in self.case.doc["facts"] if f["place"] == self.name and f["kind"] == "current")
        self.text = f"サザンカの話です。\n\n## 花\n\n- **{self.name}** — 11月26日時点でサザンカが見ごろです。[{f['id']}]\n"

    def run_check(self, *places):
        d = {**self.case.doc, **({"year_end": {"days": ["2027-01-02", "2027-01-03"], "places": list(places)}} if places else {})}
        return self.case("test_records_written").check(self.text, d)

    def test_check_blocks_closed_and_adds_the_note(self):
        r = self.run_check(place(self.name, "closed", "2026年12月29日～2027年1月3日"))
        self.assertIn("year_end_closed", [e["code"] for e in r["errors"]])
        r = self.run_check(place(self.name, "unconfirmed"))
        self.assertNotIn("year_end_closed", [e["code"] for e in r["errors"]])
        for k in ("final", "final_chat"):
            self.assertEqual(r[k].count("年末年始の開園は未確認です。"), 1)
        self.assertNotIn("年末年始", self.run_check()["final"])


class NoGate(unittest.TestCase):
    """門や開園時間のない場所(本人が示した場所だけ)には、開園の未確認を付けない。"""

    def test_named_places_have_no_note(self):
        ck = checker()
        self.assertEqual(ck.status("高尾山", "東京都")["status"], "no_gate")
        self.assertEqual(ck.status("土肥桜(土肥松原公園ほか)", "静岡県")["status"], "no_gate")
        self.assertEqual(ck.status("高尾山", "福岡県")["status"], "unconfirmed")                 # 同じ名前の別の場所
        self.assertEqual(ck.status("甲公園", "試験県")["status"], "unconfirmed")                 # 門の有無が分からない場所は今までどおり
        self.assertEqual(checker(rule("高尾山", "2026年12月29日～2027年1月3日")).status("高尾山")["status"], "closed")     # 休みの記載があれば休み
        b = brief(place("高尾山", "no_gate"), place("甲公園", "unconfirmed"))
        t = "- **高尾山** — 氷の花です。\n- **本埜白鳥の郷** — 白鳥です。\n- **甲公園** — 花です。"
        self.assertEqual(YE.add_notes(t, b), t + "年末年始の開園は未確認です。")
        self.assertEqual(YE.more_note(b, ["高尾山", "甲公園"]), "。このうち年末年始の開園が未確認の場所: 甲公園")

    def test_notices_are_pointed_to(self):
        F = GB._Facts(GB.cfg(), set())
        f = F.add("safety", "高尾山: 試験の道が通行止め", place="高尾山", source="試験", url="https://example.org/t", source_class="official", extra={"must_attach": True})
        d = {**doc("2027-01-02", "2027-01-03"), "candidates": [{"name": "高尾山", "prefecture": "東京都", "subject": "flowers", "page_tier": "typical"}], "facts": F.rows, "page_tiers": {}}
        YE.add_block(d, F, checker())
        self.assertEqual(d["year_end"]["places"][0]["notices"], [f["id"]])
        self.assertIn(f"高尾山の通行止めなどのお知らせ: [{f['id']}]", "\n".join(YE.md_lines(d)))


    def test_only_gateless_places_without_a_notice_are_looked_up_again(self):
        """手元の現況から足した候補(本埜白鳥の郷など)は、お知らせを引く前に候補に無かった。"""
        F = GB._Facts(GB.cfg(), set())
        F.add("safety", "高尾山: 試験の道が通行止め", place="高尾山", source="試験", url="https://example.org/t", source_class="official", extra={"must_attach": True})
        cands = [{"name": n, "prefecture": p} for n, p in (("高尾山", "東京都"), ("本埜白鳥の郷", "千葉県"), ("甲公園", "試験県"))]
        self.assertEqual([r["name"] for r in YE.no_gate_without_notice(F, cands, checker())], ["本埜白鳥の郷"])
        self.assertEqual(YE.no_gate_without_notice(F, cands, None), [])                          # 年末年始の日でなければ何もしない


class TypicalOfTheSameArticle(unittest.TestCase):
    def test_typical_in_the_record_becomes_a_fact(self):
        c, rows = GB.cfg(), [{**rec("甲公園", "サクラが開花"), "typical": "例年1月中旬には見ごろ"}, rec("乙公園", "サクラが開花")]
        F = GB._Facts(c, set())
        with mock.patch.object(CS, "open_records", side_effect=lambda *a, older=False, **k: [] if older else [dict(r) for r in rows]):
            CS.add_open_facts(F, "週末のおすすめは?", {"subjects": ["flowers"], "periods": [["2027-01-09", "2027-01-10"]]}, [], NOW, None, c)
        got = [f for f in F.rows if f["kind"] == "typical"]
        self.assertEqual([f["place"] for f in got], ["甲公園"])
        self.assertIn("例年1月中旬には見ごろ", got[0]["content"])


class OnePerPlace(unittest.TestCase):
    OC = {"max_known": 20, "max_known_by_subject": {"flowers": 6}, "one_per_place": {"value": ["flowers"]}}

    def names(self, recs, oc=None):
        return [(r["_name"], r.get("part")) for r in CS.capped_records(recs, oc or self.OC)]

    def test_a_place_takes_one_flower_slot(self):
        recs = [rec("甲公園", "開花", part="ハーブ園"), rec("甲公園", "見頃", part="つばき園"), rec("乙公園", "見頃", part="温室"), rec("乙公園", "見頃", "2026-12-20"), rec("丙公園", "見頃", "2026-12-19")]
        self.assertEqual(self.names(recs), [("甲公園", "ハーブ園"), ("乙公園", None), ("丙公園", None)])      # 一部だけなら新しいもの・場所全体があればそれ
        self.assertEqual(len(self.names(recs, {**self.OC, "one_per_place": None})), 5)

    def test_other_subjects_do_not_change(self):
        recs = [{**rec("甲公園", "見頃", part=p), "subject": "autumn_leaves"} for p in ("山門", "参道")]
        self.assertEqual(len(self.names(recs)), 2)

    def test_the_setting_is_on(self):
        self.assertEqual(CS.open_cfg()["one_per_place"]["value"], ["flowers"])


class RadarText(unittest.TestCase):
    def test_ended_notice_is_dropped_from_the_mark(self):
        t = "朝に氷の花が見られました。早朝開園を予定(期間: 12月24日〜27日、開園時間: 8時30分)。雨の日は中止。"
        self.assertEqual(PT.without_ended(t, "2026-12-23", DAYS[0]), "朝に氷の花が見られました。雨の日は中止。")
        self.assertEqual(PT.without_ended(t, "2026-12-23", date(2026, 12, 26)), t)
        only = "早朝開園は12月24日〜27日。"
        self.assertEqual(PT.without_ended(only, "2026-12-23", DAYS[0]), only)
        self.assertEqual(PT.without_ended("公開は12月24日〜1月5日。", "2026-12-23", DAYS[0]), "公開は12月24日〜1月5日。")


if __name__ == "__main__":
    unittest.main()
