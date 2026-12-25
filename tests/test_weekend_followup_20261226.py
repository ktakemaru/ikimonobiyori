"""指示書 biyori-followup-instructions-20261226: 週末のおすすめの続きの直し。通信しない。合成データ・一時フォルダだけ。"""
import tempfile
import unittest
from datetime import date
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB, guide_verify as GV, observations as O, page_tiers as PT, skeleton as SK, swan_pick as SW
import test_page_tiers_20261219 as TP
import test_stage75_guide as G75

NL = "\n"


def current(fid, place, state, norm, day="2026-11-09"):
    """資料の現況の事実と同じ作り方(_Facts.add): 状態の値は、文と fields から読む。"""
    row = G75.fact(fid, "current", f"{place}: {state}({int(day[5:7])}/{int(day[8:])}時点、試験町観光協会)", observed=day, place=place)
    row["fields"] = {"state": state, "state_norm": norm}
    row["values"] = GB.values(row["content"] + " " + state + " " + norm)
    return row


class NegatedPeak(unittest.TestCase):
    """第1部: 「見頃前」「見頃はまだこれから」「見頃を過ぎた」を「見頃」と読まない。資料の事実と答えの文の両方。"""

    def st(self, t):
        return GB.values(t)["states"]

    def test_the_words_are_read_with_their_own_meaning(self):
        for t in ("見頃前", "見ごろ前です", "見頃はまだこれから", "見頃はこれからです", "見頃はまだ先です", "これから見頃を迎えます"):
            self.assertEqual(self.st(t), ["見頃前"], t)
        for t in ("見頃過ぎ", "見頃を過ぎました", "見頃は過ぎ、赤い木はまばら", "見頃は終わりました", "見頃は終わりです", "見頃は終了しました", "見ごろ終了", "見頃のピークをほぼ過ぎています"):
            self.assertEqual(self.st(t), ["見頃過ぎ"], t)

    def test_still_in_peak_stays_peak(self):
        for t in ("見頃です", "まだ見頃が続いています", "見頃を迎えています", "例年の見頃の終わりに近い時期", "見頃を終えそう", "見頃はこれからも続きます", "見頃前線", "見頃は先週からです"):
            self.assertIn("見頃", self.st(t), t)
            self.assertFalse({"見頃前", "見頃過ぎ"} & set(self.st(t)), t)

    def test_leaf_and_bird_words_do_not_change(self):
        for t, want in (("色づき始め", ["色づき", "色づき始め"]), ("落葉", ["落葉"]), ("全体的に見頃終盤に入っています", ["終盤", "見頃", "見頃終盤"]), ("もみじは終盤", ["終盤"]),
                        ("まもなく見頃", ["見頃"]), ("白鳥の飛来数 278羽", ["飛来"]), ("色付き", ["色づき"])):
            self.assertEqual(self.st(t), want, t)

    def errors(self, line, *facts):
        b = G75.brief()
        b["facts"] += facts
        b["candidates"].append({"rank": 2, "name": "試験の岬", "chosen": True})
        d = "今週末のおすすめです。" + NL + NL + "- **試験の岬**(試験県) — " + line + NL + NL + "[場所]" + NL + "記録: 試験の岬" + NL + "知識: なし" + NL
        with tempfile.TemporaryDirectory() as tmp:
            return {e["code"] for e in GV.check(d, b, env={"IKIMONOBIYORI_DATA_DIR": tmp})["errors"]} & {"state_mismatch", "place_line_state_missing"}

    BLOOM = current("F101", "試験の岬", "全体的に3分咲き。場所によっては5分咲きのところもあり", "見頃前")

    def test_the_written_bloom_passes(self):
        for line in ("11/9時点で全体的に3分咲き、場所によっては5分咲きのところもあります。[F101]", "11/9時点で全体的に3分咲きです。[F101]",
                     "見頃はまだこれからで、11/9時点で全体的に3分咲きです。[F101]", "11/9時点で、見頃はこれからです。[F101]"):
            self.assertEqual(self.errors(line, self.BLOOM), set(), line)

    def test_peak_from_a_bloom_record_stops(self):
        self.assertIn("state_mismatch", self.errors("11/9時点で見頃です。[F101]", self.BLOOM))
        for line in ("見頃です。[F101]", "全体的に見頃です。[F101]", "3分咲きで、見頃です。[F101]", "11/9の発表では8分咲きです。[F101]", "11/9の発表があります。[F101]"):
            self.assertIn("place_line_state_missing", self.errors(line, self.BLOOM), line)

    def test_peak_from_a_past_record_stops(self):
        for f in (current("F101", "試験の岬", "見頃は終了しました(落葉中)", "見頃過ぎ"), current("F101", "試験の岬", "もみじは全体に終盤", "見頃過ぎ")):
            self.assertIn("state_mismatch", self.errors("11/9時点で見頃です。[F101]", f))
            self.assertIn("place_line_state_missing", self.errors("見頃です。[F101]", f))
        self.assertEqual(self.errors("11/9時点で見頃は終わりました。[F101]", current("F101", "試験の岬", "見頃は終了しました", "見頃過ぎ")), set())

    def test_the_usual_season_beside_the_state_is_not_peak_now(self):
        typ = G75.fact("F102", "typical", "試験の岬: 例年 12月下旬〜1月下旬", url="https://example.org/typ2")
        self.assertEqual(self.errors("11/9時点で3分咲きです。[F101] 見頃は例年12月下旬からです。[F102]", self.BLOOM, typ), set())
        self.assertEqual(self.errors("11/9時点で3分咲きで、これから見頃に向かう見込みです。[F101]", self.BLOOM), set())


DAY = date(2026, 12, 26)


def row(name, subject="flowers", state="状態不明", day=None, outlook=None, basis="current", **kw):
    return {"name": name, "subject": subject, "current_state": state, "current_date": day, "outlook": outlook, "basis": basis, "chosen": False, "rank": None, **kw}


def seen(fid, place, state, day, subject="flowers", norm="状態不明", part=None, cls="official", **kw):
    return {"id": fid, "kind": "current", "place": place, "content": f"{place}: {state}", "source": "試験の公園", "source_class": cls, "url": "https://example.org/x",
            "observed": day, "read_at": "2026-12-25T10:00:00+09:00", "subject": subject, "fields": {"state": state, "state_norm": norm, "part": part}, **kw}


class NewestRecord(unittest.TestCase):
    """第2部: 札・段は、いちばん新しい公式の記録で決める。"""
    LIST = "花だより(12月24日): ソシンロウバイ、スノードロップ、サザンカ"
    TYP = "見頃中の見込み"

    def tier(self, r, *facts):
        return PT.tier_of(r, list(facts), DAY, PT.policy())[0]

    def test_colored_leaves_are_not_unknown_and_not_peak(self):
        n = lambda t: O.normalize("autumn_leaves", t)  # noqa: E731
        self.assertEqual(n("参道のまわりのもみじが色づき、見ごたえがある。これから色づく木も多い"), "色づき始め")
        for t in ("イチョウが色づき、見頃を迎えています",):
            self.assertEqual(n(t), "見頃")
        for t in ("色づき前", "まつりは終了。紅葉は見ごたえがありました", "色を楽しめる所が残る", "例年は色づき、見ごたえがある", "また来年"):
            self.assertEqual(n(t), "状態不明", t)
        self.assertEqual(n("もみじが色づき、落葉も進む"), "見頃過ぎ")

    def test_a_dated_flower_list_is_this_year(self):
        r = row("試験の公園", day="2026-12-24", outlook=self.TYP)
        self.assertEqual(self.tier(r, seen("F1", "試験の公園", self.LIST, "2026-12-24")), "this_year")

    def test_monthly_lists_usual_seasons_and_notices_are_not_evidence(self):
        r = row("試験の公園", day="2026-12-24", outlook=self.TYP)
        for t in ("12月園内見ごろ予想: ネリネ、サザンカ", "12月の花の見どころ: サザンカ", "例年この時期はサザンカが咲く", "開花状況の記載なし", "サザンカはまだ咲いていません",
                  "花だよりを更新しました", "コスモスまつり開催中", ""):
            self.assertEqual(self.tier(r, seen("F1", "試験の公園", t, "2026-12-24")), "typical", t)
        self.assertEqual(self.tier(r, seen("F1", "試験の公園", self.LIST, None)), "typical")                       # 日付が無い
        self.assertEqual(self.tier(r, seen("F1", "試験の公園", self.LIST, "2026-12-05")), "typical")               # 21 日前
        self.assertEqual(self.tier(r, seen("F1", "試験の公園", self.LIST, "2026-12-24", cls="secondary")), "typical")
        self.assertEqual(self.tier(r, seen("F1", "試験の公園", "カエデ類が色とりどり", "2026-12-24", subject="autumn_leaves")), "typical")   # 別の対象の記録

    def test_the_newest_record_wins_over_an_old_state(self):
        r = row("試験寺", "autumn_leaves", "見頃", "2026-12-03", "終盤の見込み")
        f = lambda t, **k: seen("F1", "試験寺", t, "2026-12-23", subject="autumn_leaves", **k)  # noqa: E731
        self.assertEqual(self.tier(r), "typical")
        self.assertEqual(self.tier(r, f("橋のあたりに、色を楽しめる所が残る")), "this_year")
        for t in ("もみじまつり(2026終了)。今季の更新を終了します", "また来年"):
            self.assertEqual(self.tier(r, f(t)), "hidden", t)
        self.assertEqual(self.tier(r, f("終了", part="山頂")), "typical")                                         # 一部の場所の終わりで、全体を隠さない

    def test_past_places_stay_hidden(self):
        r = row("試験の公園", day="2026-12-24", outlook="見頃を過ぎている見込み")
        self.assertEqual(self.tier(r, seen("F1", "試験の公園", self.LIST, "2026-12-24")), "hidden")

    def test_an_ended_flower_does_not_make_its_older_record_evidence(self):
        r = row("試験の公園", outlook=self.TYP)
        end = seen("F1", "試験の公園", "コスモスは見納めです", "2026-12-20")
        self.assertEqual(self.tier(r, end, seen("F2", "試験の公園", "コスモスが咲いています", "2026-12-10")), "typical")
        self.assertEqual(self.tier(r, end, seen("F2", "試験の公園", "サザンカが咲いています", "2026-12-10")), "this_year")

    def test_a_dated_place_with_the_unconfirmed_badge_is_warned(self):
        f = seen("F1", "試験の公園", self.LIST, "2026-12-24")
        b = {"dates": {"today": "2026-12-26", "periods": [["2026-12-26", "2026-12-27"]]}, "facts": [f]}
        text = "- **試験の公園**(試験県) — 12月24日の花だよりにサザンカの名前があります。"
        self.assertEqual(len(PT.badge_conflicts(b, text, ["試験の公園"], ["F1"])), 1)
        self.assertEqual(PT.badge_conflicts(b, text, [], ["F1"]), [])
        self.assertEqual(PT.badge_conflicts(b, text, ["試験の公園"], []), [])
        self.assertEqual(PT.badge_conflicts(b, "- **試験の公園** — 例年12月に咲きます。", ["試験の公園"], ["F1"]), [])


class HiddenAdviceAndZeroBirds(unittest.TestCase):
    """第3部 1・2: ページで出さない場所をすすめたら警告(止めない)。「0羽」「見られません」は今年の裏づけにしない。"""

    def check(self, line, bt):
        b = G75.brief()
        b["facts"].append(current("F101", "試験の岬", "全体的に3分咲き", "見頃前"))
        b["candidates"].append({"rank": 2, "name": "試験の岬", "chosen": True})
        b["page_tiers"] = bt
        d = "今週末のおすすめです。" + NL + NL + line + NL + NL + "[場所]" + NL + "記録: 試験の岬" + NL + "知識: なし" + NL
        with tempfile.TemporaryDirectory() as tmp:
            return GV.check(d, b, env={"IKIMONOBIYORI_DATA_DIR": tmp})

    LINE = "- **試験の岬**(試験県) — 11/9時点で全体的に3分咲きです。[F101]"

    def test_a_hidden_place_is_warned_but_does_not_stop(self):
        hid = {"shown": [], "more": [], "hidden": [{"name": "試験の岬", "why": "past"}]}
        got, plain = self.check(self.LINE, hid), self.check(self.LINE, {"shown": [], "more": [], "hidden": []})
        self.assertEqual(got["errors"], plain["errors"])
        self.assertEqual([w for w in got["warnings"] if w not in plain["warnings"]], PT.hidden_advice({"page_tiers": hid}, ["試験の岬"]))
        self.assertIn("見頃を過ぎた", got["warnings"][-1])

    def test_a_place_shown_for_another_subject_or_a_caution_is_not_warned(self):
        hid = [{"name": "試験の岬", "why": "past"}]
        self.assertEqual(PT.hidden_advice({"page_tiers": {"shown": [{"name": "試験の岬"}], "more": [], "hidden": hid}}, ["試験の岬"]), [])
        self.assertEqual(PT.hidden_advice({"page_tiers": {"shown": [], "more": ["試験の岬"], "hidden": hid}}, ["試験の岬"]), [])
        got = self.check("## 注意" + NL + self.LINE, {"shown": [], "more": [], "hidden": hid})
        self.assertFalse([w for w in got["warnings"] if "出さない場所" in w])
        self.assertEqual(PT.hidden_advice({}, ["試験の岬"]), [])

    def tier(self, *facts, subject="birds"):
        return PT.tier_of(row("試験の池", subject, day="2026-12-24"), list(facts), DAY, PT.policy())[:2]

    def test_zero_birds_is_not_evidence(self):
        f = lambda t, day="2026-12-24", **k: seen("F1", "試験の池", t, day, subject="birds", **k)  # noqa: E731
        for t in ("白鳥の飛来数 0羽", "コハクチョウ:0 羽", "今季の白鳥は見られません", "まだ飛来していません"):
            self.assertEqual(self.tier(f(t)), ("hidden", "none_seen"), t)
        for t in ("白鳥の飛来数 278羽", "10羽", "1,200羽", "オオハクチョウ 0羽、コハクチョウ 12羽", "2026年の野鳥公園 38種", "コガモが多く見られます"):
            self.assertNotEqual(self.tier(f(t))[1], "none_seen", t)
        self.assertEqual(self.tier(f("白鳥 12羽", "2026-12-10"), f("白鳥 0羽")), ("hidden", "none_seen"))              # 新しいほうが 0 羽
        self.assertNotEqual(self.tier(f("白鳥 0羽", "2026-12-10"), f("白鳥 12羽"))[1], "none_seen")
        self.assertNotEqual(self.tier(f("白鳥 0羽", part="東の池"))[1], "none_seen")
        self.assertNotEqual(self.tier(f("氷の花は見られません"), subject="flowers")[1], "none_seen")


class OlderRecords(unittest.TestCase):
    """第3部 3: 新しい公式の記録がある場所の、古い記録を資料から外す。"""

    def left(self, *rows, block=None, keep=()):
        rows = list(rows)
        GB._drop_older_current(rows, block if block is not None else {}, keep)
        return [f["id"] for f in rows]

    def leaf(self, fid, day, text="見頃", **k):
        return seen(fid, "試験寺", text, day, subject="autumn_leaves", **k)

    def test_the_older_record_goes_and_the_newer_stays(self):
        self.assertEqual(self.left(self.leaf("F1", "2026-12-03"), self.leaf("F2", "2026-12-23", "落葉")), ["F2"])
        self.assertEqual(self.left(self.leaf("F1", "2026-12-23"), self.leaf("F2", "2026-12-23", "落葉")), ["F1", "F2"])          # 同じ日
        self.assertEqual(self.left(self.leaf("F1", "2026-12-03"), self.leaf("F2", "2026-12-23", cls="secondary")), ["F1", "F2"])  # 新しいほうが公式でない
        self.assertEqual(self.left(self.leaf("F1", "2026-12-03"), self.leaf("F2", "2026-12-23", "")), ["F1", "F2"])               # 休園のお知らせだけ

    def test_other_parts_flowers_and_subjects_stay(self):
        self.assertEqual(self.left(self.leaf("F1", "2026-12-03", part="山頂"), self.leaf("F2", "2026-12-23", part="山麓")), ["F1", "F2"])
        self.assertEqual(self.left(self.leaf("F1", "2026-12-03"), seen("F2", "試験寺", "ロウバイが見頃", "2026-12-23")), ["F1", "F2"])
        a, b = seen("F1", "試験の公園", "サザンカが見頃", "2026-12-03"), seen("F2", "試験の公園", "ロウバイが咲き始め", "2026-12-23")
        self.assertEqual(self.left(a, b), ["F1", "F2"])
        self.assertEqual(self.left(a, seen("F2", "試験の公園", "サザンカは見納め、ロウバイが咲き始め", "2026-12-23")), ["F2"])
        self.assertEqual(self.left(seen("F1", "試験の公園", "見頃です", "2026-12-03"), b), ["F1", "F2"])                          # どの花の記録か分からない

    def test_used_facts_and_asked_places_stay(self):
        old, new = self.leaf("F1", "2026-12-03"), self.leaf("F2", "2026-12-23")
        self.assertEqual(self.left(old, new, keep=["F1"]), ["F1", "F2"])
        self.assertEqual(self.left(old, new, block={"places": [{"name": "試験寺"}]}), ["F1", "F2"])
        block = {"open": {"known": [{"fact": "F1"}, {"fact": "F2"}]}}
        self.assertEqual(self.left(old, new, block=block), ["F2"])
        self.assertEqual(block["open"]["known"], [{"fact": "F2"}])


class FallbackBirdLead(unittest.TestCase):
    """第3部 4: 控えの答えの野鳥の節の冒頭。"""

    def test_dated_records_and_no_records(self):
        t = SK.cfg()
        p = {"name": "試験の池", "subject": "birds", "has_current": False}
        self.assertIsNone(SK.lead_for([dict(p, dated_text=True)], t))
        self.assertEqual(SK.lead_for([dict(p)], t), t["lead_no_current"])
        self.assertEqual(SK.lead_for([dict(p, dated_text=True, old_record=True)], t), t["lead_no_current"])
        self.assertEqual(SK.lead_for([dict(p, subject="flowers", dated_text=True)], t), t["lead_no_current"])


class PageLines(unittest.TestCase):
    """第3部 7・8: 札は続けて 2 つ出さない。例年の文は利用者の言葉。「ほかに」は今年の裏づけがある場所が先。"""

    def test_the_usual_season_line_is_plain(self):
        p = PT.plain_typical
        self.assertEqual(p("国民公園協会: 12月の欄に紅葉(カエデ、ハナノキなど)", "国民公園協会 新宿御苑"), "12月にカエデやハナノキなどの紅葉が案内されています")
        self.assertEqual(p("公式: モミジ類 10月下旬〜12月上旬(日本庭園など)", "試験の公園"), "モミジ類 10月下旬〜12月上旬(日本庭園など)")
        for t in ("11月下旬～12月下旬", "別の出どころ: 12月", "神奈川の秋バラは例年10月中旬～11月上旬頃のスポットが多い"):
            self.assertEqual(p(t, "試験の公園"), t)

    def page(self, rows, facts=()):
        b = {"dates": {"today": "2026-12-26", "periods": [["2026-12-26", "2026-12-27"]]}, "candidates": rows, "facts": list(facts)}
        PT.assign(b)
        return PT.page_plan(b, "", [])

    def test_more_puts_this_years_places_first_with_the_date(self):
        got = self.page([row("例年の丘%d" % i, outlook="見頃中の見込み", basis="typical") for i in range(9)]
                        + [row("試験寺", "autumn_leaves", "見頃", "2026-12-23", "見頃中の見込み")],
                        [seen("F1", "試験寺", "見頃", "2026-12-23", subject="autumn_leaves", norm="見頃")])
        self.assertEqual(got["more"][0], "試験寺")
        self.assertTrue(got["more_line"].startswith("ほかに: 試験寺(12/23時点)、例年の丘"), got["more_line"])


class OneTypicalPlace(TP.Page):
    """下の段の場所が 1 つだけのページ。ほかのテストは test_page_tiers_20261219 で動く。"""

    def test_one_place_has_one_badge(self):
        with mock.patch.object(PT, "policy", return_value={**PT.policy(), "max_places": {"value": 7}}):
            _r, html = self.make()
        lower = html.split("<h2>例年の見頃にあたる場所</h2>", 1)[1].split("<h2>", 1)[0]
        self.assertEqual(lower.count('<section class="place">'), 1)
        self.assertEqual(lower.count("例年の目安・今年の様子は未確認"), 1)


for _n in [n for n in dir(TP.Page) if n.startswith("test_")]:
    setattr(OneTypicalPlace, _n, None)


class PlacePoints(unittest.TestCase):
    """第3部 6: 名所の件が無い場所の座標の表。名前と都県がちょうど同じ候補だけ。野鳥には使わない。"""

    def fill(self, **kw):
        r = {**dict.fromkeys(GB.PLACE_KEYS), **kw}
        GB.fill_places_by_name([r], GB.cfg())
        return r["lat"], r["lon"]

    def test_only_the_same_name_and_prefecture(self):
        from ikimonobiyori import regional
        box = {**regional.load_policy()["coordinates"]["spot_bounds_by_prefecture"], **regional.load_policy()["coordinates"]["bounds_by_prefecture"]}
        for e in GB.cfg()["concierge_fields"]["place_points"]:
            self.assertEqual(self.fill(name=e["name"], prefecture=e["prefecture"], subject="autumn_leaves"), (e["lat"], e["lon"]))
            self.assertEqual(self.fill(name=e["name"], prefecture="千葉県", subject="autumn_leaves"), (None, None))
            self.assertTrue(e["source"] and e["checked_on"] and e["city"])
            b = box[e["prefecture"]]
            self.assertTrue(b["lat"][0] <= e["lat"] <= b["lat"][1] and b["lon"][0] <= e["lon"] <= b["lon"][1])
        self.assertEqual(self.fill(name="野川公園", prefecture="東京都", subject="birds"), (None, None))
        self.assertEqual(self.fill(name="湯ノ湖", prefecture="栃木県", subject="birds"), (36.8, 139.4))


class SeenDay(unittest.TestCase):
    """「ほかに」の日付は、様子を書いた記録の日。休園のお知らせだけの記録の日にしない。"""

    def test_a_notice_only_record_does_not_move_the_date(self):
        r = {"name": "試験公園", "subject": "birds"}
        ok = {"id": "F1", "kind": "current", "place": "試験公園", "content": "試験公園: 34種(12/25時点、試験)", "observed": "2026-12-25", "fields": {"state": "34種"}}
        no = {"id": "F2", "kind": "current", "place": "試験公園", "content": "試験公園: 状態不明(12/26時点、試験)", "observed": "2026-12-26", "fields": {}}
        self.assertEqual(PT._seen_day(r, {"candidates": [r], "facts": [no, ok]}), date(2026, 12, 25))
        self.assertIsNone(PT._seen_day(r, {"candidates": [r], "facts": [no]}))


class ClosedSpan(unittest.TestCase):
    """第6部 [仮]: 対象の日が全部休園の場所は出さない。施設だけの休み・1 日でも開く期間では隠さない。"""

    def got(self, text, a=date(2027, 1, 2), b=date(2027, 1, 3), P=None):
        f = {"id": "F9", "kind": "safety", "place": "試験公園", "content": "試験公園: " + text, "observed": None}
        return PT.closed_span("試験公園", [f], a, b, P or PT.policy())

    def test_closed_on_every_day(self):
        for text in ("年末年始は休園(12月28日〜1月4日)", "年末年始は休園(2026年12月28日〜2027年1月4日)", "年内は12月28日まで。12月29日〜1月3日は完全閉園"):
            self.assertEqual(self.got(text)["fact"], "F9", text)
        self.assertEqual(self.got("年末年始は休園(12月28日〜1月4日)")["until"], "2026-12-27")
        f = {"id": "F9", "kind": "safety", "place": "試験公園", "content": "試験公園: 年末年始は休園(12月28日〜1月4日)", "observed": None}
        r = {"name": "試験公園", "subject": "birds", "basis": "current", "current_state": "確認", "current_date": "2026-12-25"}
        self.assertEqual(PT.tier_of(r, [f], date(2027, 1, 2), PT.policy(), last=date(2027, 1, 3))[:2], ("hidden", "closed"))

    def test_not_hidden(self):
        self.assertIsNone(self.got("年末年始は休園(12月28日〜1月4日)", date(2026, 12, 26), date(2026, 12, 27)))      # 休みの前
        self.assertIsNone(self.got("年末年始は休園(12月28日〜1月2日)"))                                             # 1/3 は開いている
        self.assertIsNone(self.got("自然観察センターは年末年始は休館(12月28日〜1月4日)"))                              # 施設だけの休み
        self.assertIsNone(self.got("温室は年末年始は休園(12月28日〜1月4日)"))
        self.assertIsNone(self.got("工事のため休園(1月2日〜1月3日)"))                                               # 年が分からない
        self.assertIsNone(self.got("年末年始は休園(2025年12月28日〜2026年1月4日)"))                                  # 去年
        P = PT.policy()
        self.assertIsNone(self.got("年末年始は休園(12月28日〜1月4日)", P={**P, "closed_span": {**P["closed_span"], "enabled": False}}))


class SwanPick(unittest.TestCase):
    """第4部 [仮]: 近場の冬の白鳥を候補に 1 件。照合では強制しない。"""

    def pick(self, *facts, km=44, days=(date(2026, 12, 26),), subject="birds"):
        cands = [{"name": p, "subject": subject, "distance_km": km + i, "distance_text": "直線で約44km", "prefecture": "試験県", "city": "試験市"} for i, p in enumerate(("試験の池", "試験の沼"))]
        return SW.pick(list(facts), cands, list(days), date(2026, 12, 26), SW.cfg(), 50)

    def swan(self, text="白鳥の飛来数 278羽", day="2026-12-16", place="試験の池", **k):
        return seen("F1", place, text, day, subject="birds", **{"record_kind": "白鳥", **k})

    def test_a_near_place_with_a_recent_official_count(self):
        got = self.pick(self.swan())
        self.assertEqual((got["name"], got["count"], got["date"], got["fact"]), ("試験の池", 278, "2026-12-16", "F1"))
        md = NL.join(SW.md_lines({"swan_pick": got}))
        self.assertIn("その後の数は確かめていません", md)
        self.assertIn("12/16時点", md)
        self.assertEqual(self.pick(self.swan(), self.swan(place="試験の沼", day="2026-12-20"))["name"], "試験の沼")      # 新しいほう
        self.assertEqual(SW.count("白鳥 5,395羽", SW.cfg()), 5395)

    def test_not_shown(self):
        self.assertIsNone(self.pick(self.swan(day="2026-12-11")))                              # 15 日前
        self.assertIsNotNone(self.pick(self.swan(day="2026-12-12")))                           # 14 日前
        self.assertIsNone(self.pick(self.swan("白鳥の飛来数 0羽")))
        self.assertIsNone(self.pick(self.swan(day="2026-12-14"), self.swan("白鳥の飛来数 0羽", day="2026-12-21")))   # 新しい記録が 0 羽
        self.assertIsNone(self.pick(self.swan(cls="secondary")))
        self.assertIsNone(self.pick(self.swan("カモ 120羽", record_kind="水鳥")))
        self.assertIsNone(self.pick(self.swan(), km=51))
        self.assertIsNone(self.pick(self.swan("白鳥が来ています")))                              # 数が無い
        self.assertIsNone(self.pick(self.swan(), days=(date(2027, 7, 3),)))                    # 時期の外
        self.assertEqual(SW.md_lines({}), [])

    def test_only_open_questions_and_never_enforced(self):
        from datetime import datetime
        f, now = [self.swan()], datetime(2026, 12, 26, 8)
        cands = [{"name": "試験の池", "subject": "birds", "distance_km": 44}]
        cond = {"route": "plan", "periods": [["2026-12-26", "2026-12-27"]]}
        self.assertIsNotNone(SW.find("今週末のおすすめ教えて", cond, f, cands, now, GB.cfg()))
        self.assertIsNone(SW.find("今週末の紅葉のおすすめは?", {**cond, "subjects": ["autumn_leaves"]}, f, cands, now, GB.cfg()))
        self.assertIsNone(SW.find("今週末のおすすめ教えて", {**cond, "region": "静岡"}, f, cands, now, GB.cfg()))
        self.assertIsNone(SW.find("今週末のおすすめ教えて", cond, f, cands, now, {**GB.cfg(), "swan_pick": {**SW.cfg(), "enabled": False}}))
        b = G75.brief()
        d = "今週末のおすすめです。" + NL + NL + "[場所]" + NL + "記録: なし" + NL + "知識: なし" + NL
        with tempfile.TemporaryDirectory() as tmp:
            env = {"IKIMONOBIYORI_DATA_DIR": tmp}
            self.assertEqual(GV.check(d, b, env=env)["errors"], GV.check(d, {**b, "swan_pick": self.pick(*f)}, env=env)["errors"])


if __name__ == "__main__":
    unittest.main()
