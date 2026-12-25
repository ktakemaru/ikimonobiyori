"""指示書 biyori-auto-instructions-20261225 の第1部: 週末のおすすめが「控えの答え」になった件の直し。通信しない。合成データ・一時フォルダだけ。"""
import json
import tempfile
import unittest
import unittest.mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import answer_gates as AG, answer_plan as AP, answer_run as AR
from ikimonobiyori import ask_verify as V, guide_brief as GB, guide_verify as GV, official_pages as OP, skeleton as SK
import test_stage75_guide as G75
from test_stage63a import facts_doc, spot, subj

NL = "\n"
NOTE = "同じ園内でも満開の場所と遅咲きの場所があり、そろって咲くわけではない"


def note_spot(date=None, **kw):
    return spot("試験の岬", 20, state="見頃前", subject="flowers", city="岬市",
                notices=[{"text": NOTE, "date": date, "url": "https://hana.example.org/cape", "publisher": "試験市"}], **kw)


class NoticeWords(unittest.TestCase):
    """1-1: 記録の注意書きの中の状態の語を、今の状態と読まない。"""

    def setUp(self):
        self.f = facts_doc({"flowers": subj("flowers", note_spot(), spot("試験の丘", 40, subject="flowers", city="丘町"))})
        self.plan = AP.build(self.f, "flowers")
        self.text = SK.compose(self.f, self.plan)
        self.line = next(l for l in self.text.splitlines() if NOTE in l)

    def codes(self, text):
        return [e["detail"] for e in AR.gate_check(text, self.f, self.plan, ())["errors"] if e["code"] == "unknown_state"]

    def test_the_recorded_notice_line_passes(self):
        self.assertEqual(self.codes(self.text), [])

    def bad_pick(self):
        return NL.join(l + "満開です。" if l.startswith(("①", "②")) and "試験の岬" in l else l for l in self.text.splitlines()) + NL

    def test_a_pick_line_with_an_unrecorded_state_still_stops(self):
        self.assertIn("満開", self.codes(self.bad_pick()))

    def test_a_notice_line_with_an_added_state_still_stops(self):
        bad = self.text.replace(self.line, self.line + "今は落葉です。")
        self.assertIn("落葉", self.codes(bad))
        self.assertIn("満開", self.codes(self.text.replace(self.line, "試験の岬: いまは満開の場所がある(公式のお知らせ)")))

    def test_an_error_only_in_the_notices_drops_the_line_not_the_place(self):
        bad = self.text.replace(self.line, "試験の岬: いまは満開の場所がある(公式のお知らせ)")
        g = AR.gate_check(bad, self.f, self.plan, ())
        self.assertFalse(g["ok"])
        got = AR.partial_answer(self.f, self.plan, g, [], False, ())
        self.assertEqual(got["removed"], [])
        self.assertIn("① ", got["text"])
        self.assertIn("試験の岬", got["text"])
        self.assertNotIn("満開", got["text"])
        self.assertNotIn(AP.load_policy()["skeleton"]["before_heading"], got["text"])      # 中身のない見出しを残さない

    def test_an_error_in_a_pick_line_still_drops_the_place(self):
        got = AR.partial_answer(self.f, self.plan, AR.gate_check(self.bad_pick(), self.f, self.plan, ()), [], False, ())
        self.assertEqual(got["removed"], ["試験の岬"])

    def test_a_safety_error_in_the_notices_is_still_by_place(self):
        i = self.text.splitlines().index(self.line)
        loc = AG.localize([{"code": "x", "gate": "safety", "detail": "", "line": i}], self.text, self.plan)
        self.assertIn("試験の岬", loc["by_candidate"])

    def test_the_form_with_and_without_a_date(self):
        self.assertTrue(self.line.endswith("(公式のお知らせ)"))
        self.assertNotIn("(時点の", self.text)
        self.assertTrue(OP.notice_lines([note_spot("2026-11-07")])[0]["line"].endswith("(11/7時点の公式のお知らせ)"))

    def test_an_undated_notice_with_a_festival_word_is_not_a_mix(self):
        c = spot("試験の花園", subject="flowers", festivals=[{"name": "菊まつり", "url": "https://hana.example.org/f", "period_line": "主催者が設定した期間: まつり期間中(11/1〜11/30)"}])
        f = facts_doc({"flowers": subj("flowers", c)})
        head = "① 試験の花園: 今の状況は見頃(11/7時点、試験市)。例年の見頃: 11月。" + NL + NL
        codes = lambda t: [e["code"] for e in V.check(t, f)["answer_errors"]]  # noqa: E731
        self.assertNotIn("festival_mixed_with_state", codes(head + "試験の花園: まつり期間中は開園時点から混みます(公式のお知らせ)" + NL))
        self.assertIn("festival_mixed_with_state", codes(head + "試験の花園: まつり期間中は開園時点から混みます" + NL))


class VerifyRecord(unittest.TestCase):
    """1-4: 不合格の中身(どの行のどの文が何で落ちたか)と、その回の下書きを残す。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}
        self.b = G75.brief()
        GB.save(self.b, self.env)

    def tearDown(self):
        self.tmp.cleanup()

    def test_details_and_drafts_are_kept(self):
        bad = "秋の話です。\n試験の渓谷は11/9時点で見頃です。" + G75.PLACES
        good = "試験の渓谷は11/9時点で見頃です。[F001]" + G75.PLACES
        GV.run(bad, self.b["id"], now=G75.NOW, env=self.env)
        GV.run(good, self.b["id"], now=G75.NOW, env=self.env)
        d = GB.brief_dir(self.env)
        st = json.loads((d / f"{self.b['id']}.verify.json").read_text(encoding="utf-8"))
        h = st["history"][0]
        self.assertEqual(h["errors"], [x["code"] for x in h["details"]])       # 今ある読み手の形(code の一覧)は変えない
        x = next(x for x in h["details"] if x["code"] == "unmarked_now_state")
        self.assertEqual((x["line"], x["sentence"]), (2, "試験の渓谷は11/9時点で見頃です。"))
        self.assertTrue(x["detail"])
        self.assertEqual(st["history"][1]["details"], [])
        self.assertEqual((d / f"{self.b['id']}.draft-1.md").read_text(encoding="utf-8"), bad)
        self.assertEqual((d / f"{self.b['id']}.draft-2.md").read_text(encoding="utf-8"), good)


def bird(name, km, cur=None, **kw):
    return {**spot(name, km, state=None, subject="birds", city="鳥町"), "typical": [], "typical_line": None, "current": cur, "current_unknown": False, **kw}


CLASS_CUR = {"state": "状態不明", "state_raw": "", "state_date": None, "read_at": "2026-11-07T09:00:00+09:00", "publisher": "試験区", "display": None,
             "url": "https://ward.example.org/kouza", "source_class": "official", "freshness": "very_stale", "age_days": 40, "symbol_only": True}
CLASS_EVENT = {"name": "親子の野鳥観察会(小学生と保護者・要申込・10組)", "start": "2026-11-08", "end": "2026-11-08", "url": "https://ward.example.org/kouza",
               "publisher": "試験区", "source_class": "official"}
COUNT_CUR = {**CLASS_CUR, "state_raw": "2026年11月6日の公園 38種(カワセミ・ノスリ)", "display": "38種", "state_date": "2026-11-06", "publisher": "試験公園",
             "url": "https://park.example.org/today", "freshness": "fresh", "age_days": 1, "symbol_only": False}


class ClassVenue(unittest.TestCase):
    """1-5: 講座の会場(根拠が行事と「状態不明」だけ)を、野鳥の名所として出さない。"""

    def setUp(self):
        self.venue = bird("試験川の広場", 10, CLASS_CUR, events=[CLASS_EVENT])
        self.park = bird("試験の鳥公園", 9, COUNT_CUR, season_line="この時期に見られる鳥: 11/6の試験公園の観察の記録があります")
        self.f = facts_doc({"birds": subj("birds", self.venue, self.park)})

    def test_the_venue_is_not_picked_and_the_park_is(self):
        plan = AP.build(self.f, "birds")
        self.assertEqual([p["name"] for p in plan["picks"]], ["試験の鳥公園"])
        row = next(r for r in plan["ranking"] if r["name"] == "試験川の広場")
        self.assertEqual((row["where"], row["reason"]), ("not_adopted", "event_only"))

    def test_a_place_with_any_other_ground_is_still_a_place(self):
        for kw in ({"season_birds": [{"kind": "page", "text": "カワセミ"}]}, {"typical": [{"text": "冬"}]}, {"pages": [{"url": "https://park.example.org/"}]}):
            self.assertFalse(AP.event_only({**self.venue, **kw}), kw)
        self.assertFalse(AP.event_only({**self.venue, "current": COUNT_CUR}))
        self.assertFalse(AP.event_only({**self.venue, "events": []}))
        self.assertTrue(AP.event_only(self.venue))

    def test_an_event_page_is_not_an_observation_record(self):
        from ikimonobiyori import observations as O
        pol = O.load_policy()
        self.assertEqual(O.season_line({"current": CLASS_CUR}, pol), pol["birds"]["season_labels"]["unknown"])
        self.assertIn("試験公園", O.season_line({"current": COUNT_CUR}, pol))

    def test_the_event_stays_as_an_event_with_its_conditions_only(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "facts.json").write_text(json.dumps(self.f, ensure_ascii=False), encoding="utf-8")
            (Path(d) / "answer_plan.json").write_text(json.dumps(AP.build(self.f, "birds"), ensure_ascii=False), encoding="utf-8")
            c = GB.cfg()
            cands, picks, extra = GB._candidates(d, c)
            self.assertEqual([r["name"] for r in cands], ["試験の鳥公園"])
            F = GB._Facts(c, {})
            GB._plan_facts(F, d, cands, picks, extra)
        mine = [f for f in F.rows if f.get("place") == "試験川の広場"]
        self.assertEqual([f["kind"] for f in mine], ["event"])
        self.assertIn("小学生と保護者・要申込", mine[0]["content"])


class RecordedCount(unittest.TestCase):
    """1-6: 日付つきの公式の記録(38種)があるとき、「公式の最近の観察記録は確認できていません」を出さない。"""

    def text(self, cur):
        f = facts_doc({"birds": subj("birds", bird("試験の鳥公園", 9, cur, season_line="この時期に見られる鳥の記録は見つかっていません"))})
        return SK.compose(f, AP.build(f, "birds"))

    def test_the_note(self):
        note = AP.load_policy()["birds_no_current"]["note"]
        t = self.text(COUNT_CUR)
        self.assertIn("38種(11/6時点", t)
        self.assertNotIn(note, t)
        plan = AP.build(facts_doc({"birds": subj("birds", bird("試験の鳥公園", 9, {**COUNT_CUR, "state_date": None}))}), "birds")
        self.assertEqual([p.get("note") for p in plan["picks"]], [note])                    # 日付の無い記録だけなら、今までどおり断る


class PageDetails(unittest.TestCase):
    """1-6: ページの出典のリンクと、ページでは要らない案内。"""

    def hrefs(self, s):
        import re
        from ikimonobiyori import guide_answer_page as GAP
        out = GAP.linkify(s)
        return re.findall(r'href="([^"]+)"', out), re.sub(r"<[^>]+>", "", out)

    def test_the_link_stops_before_the_sentence(self):
        s = "気象庁ホームページ(https://www.data.example.go.jp/sakura/ruinenchi.html)。平年の目安は、観測値をもとに計算"
        self.assertEqual(self.hrefs(s), (["https://www.data.example.go.jp/sakura/ruinenchi.html"], s))
        self.assertEqual(self.hrefs("https://a.example.jp/x。次の文")[0], ["https://a.example.jp/x"])
        self.assertEqual(self.hrefs("https://a.example.jp/x)、次")[0], ["https://a.example.jp/x"])

    def test_brackets_and_kanji_inside_a_url_are_kept(self):
        u = "https://commons.example.org/wiki/File:Narcissus_(cape)_2.jpg"
        self.assertEqual(self.hrefs(u)[0], [u])
        self.assertEqual(self.hrefs("(" + u + ")")[0], [u])
        k = "https://www.example.jp/tokyo/things-to-do/百花園-梅まつり"
        self.assertEqual(self.hrefs(k)[0], [k])

    def test_the_page_offer_is_not_on_the_page(self):
        from ikimonobiyori import guide_answer_page as GAP, offers as OF
        offer = next(o["text"] for o in OF.load()["offers"] if o["id"] == "photo_page")
        self.assertEqual(GAP.without_page_offer("答えです。" + NL + NL + offer + NL), "答えです。" + NL + NL)


class Trim(unittest.TestCase):
    """[仮] 1-2: 書き直しを使い切った不合格が行で直せる誤りだけなら、その行だけ外して新しい形で出す。"""
    PLACES = ("試験の滝", "試験の沼", "試験の丘")
    BAD = "- **試験の渓谷**(試験県) — 11/9時点で落葉しています。[F001]"             # state_mismatch・place_line_state_missing

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}
        self.b = G75.brief()
        for i, p in enumerate(self.PLACES):
            self.b["candidates"].append({"rank": i + 2, "name": p, "chosen": True})
            self.b["facts"].append(G75.fact(f"F10{i}", "current", f"{p}: 見頃(11/9時点、試験町観光協会)", observed="2026-11-09", place=p))
        GB.save(self.b, self.env)

    def tearDown(self):
        self.tmp.cleanup()

    def draft(self, bad=None, places=PLACES, lead="今週末は、試験の滝がおすすめです。", extra=""):
        rows = [f"- **{p}**(試験県) — 11/9時点で見頃です。[F10{self.PLACES.index(p)}]" for p in places]
        return "\n".join([lead, "", "## 渓谷", bad or self.BAD, "", "## 紅葉", *rows, extra, "", "[場所]", "記録: " + "、".join(["試験の渓谷", *places]), "知識: なし", ""])

    def third(self, draft):
        for _ in range(2):
            self.assertEqual(GV.run(draft, self.b["id"], now=G75.NOW, env=self.env)["status"], "FAIL")
        return GV.run(draft, self.b["id"], now=G75.NOW, env=self.env)

    def test_the_line_is_removed_and_the_rest_is_sent(self):
        r = self.third(self.draft())
        self.assertEqual(r["status"], GV.TRIMMED, GV.report(r))
        self.assertNotIn("試験の渓谷", r["text"])
        self.assertNotIn("## 渓谷", r["text"])                          # 空になった見出しも外す
        for p in self.PLACES:
            self.assertIn(p, r["text"])
        self.assertEqual([t["place"] for t in r["trimmed"]], ["試験の渓谷"])
        st = json.loads((GB.brief_dir(self.env) / f"{self.b['id']}.verify.json").read_text(encoding="utf-8"))["history"][-1]
        self.assertEqual((st["status"], st["trimmed"][0]["place"]), (GV.TRIMMED, "試験の渓谷"))
        doc = json.loads(GV.last_guide_path(self.env).read_text(encoding="utf-8"))
        self.assertEqual(set(doc["cited"]), {"F100", "F101", "F102"})       # ページ・出典は合格と同じ道(外した事実は出典に残らない)
        self.assertIn("full_text", doc)
        self.assertTrue(GV.accepts(r["text"], now=G75.NOW, env=self.env))

    def test_the_removed_place_is_not_left_in_the_lead(self):
        r = self.third(self.draft(lead="今週末は、試験の渓谷と試験の滝がおすすめです。"))
        self.assertEqual(r["status"], GV.TRIMMED, GV.report(r))
        self.assertTrue(r["text"].startswith("今回は、試験の滝、試験の沼、試験の丘を紹介します。"), r["text"])
        self.assertNotIn("試験の渓谷", r["text"])

    def test_the_first_two_failures_are_still_sent_back(self):
        self.assertEqual(GV.run(self.draft(), self.b["id"], now=G75.NOW, env=self.env)["status"], "FAIL")

    def test_an_error_not_on_the_list_falls_back(self):
        r = self.third(self.draft(extra="入園料は600円です。[F004]"))          # value_mismatch
        self.assertEqual((r["status"], r["text"]), ("FALLBACK", "今の形の答え\n"))
        r2 = GV.trim_draft(self.draft(), [{"code": "current_research_skipped", "line": 4, "sentence": self.BAD}], self.b)
        self.assertIsNone(r2)

    def test_too_few_places_falls_back(self):
        r = self.third(self.draft(places=self.PLACES[:2]))
        self.assertEqual(r["status"], "FALLBACK")

    def test_safety_lines_are_never_removed(self):
        bad = "- **試験の渓谷**(試験県) — 11/9時点で落葉しています。[F001] 11/1〜11/30は林道が通行止めです。[F005]"
        self.assertEqual(self.third(self.draft(bad))["status"], "FALLBACK")
        codes = set(GB.cfg()["trim"]["codes"])
        self.assertFalse(codes & {"unmarked_closure", "closure_not_fact", "current_research_skipped", "event_pick_missing", "unread_sources_missing"})

    def test_an_error_in_the_cautions_falls_back(self):
        d = self.draft(bad="- **試験の渓谷**(試験県) — 11/9時点で見頃です。[F001]", extra="\n## 注意\n- 試験の沼は今、落葉しています。")
        self.assertEqual(self.third(d)["status"], "FALLBACK")

    def test_switching_off_restores_the_old_way(self):
        c = json.loads(json.dumps(GB.cfg(), ensure_ascii=False))
        c["trim"]["enabled"] = False
        e = GV.check(self.draft(), self.b, env=self.env)["errors"]
        self.assertTrue(e)
        self.assertIsNone(GV.try_trim(self.draft(), e, self.b, c, self.env))
        self.assertIsNotNone(GV.try_trim(self.draft(), e, self.b, GB.cfg(), self.env))


class SimplePage(unittest.TestCase):
    """[仮] 1-3: 今までの形の答え(控え)をページにするとき。"""

    def setUp(self):
        from ikimonobiyori import guide_answer_page as GAP, page_tiers as PT
        self.GAP = GAP
        self.note = GAP.cfg()["simple"]["note"]
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}
        self.b = {**G75.brief(), "origin": "東京"}
        base = {"subject": "autumn_leaves", "basis": "current", "outlook": "見頃中の見込み", "current_state": "見頃", "current_date": "2026-11-09", "chosen": True}
        self.b["candidates"] = [{**base, "rank": 1, "name": "試験の渓谷", "place_id": "t:1", "lat": 35.7, "lon": 139.2},
                                {**base, "rank": 2, "name": "書いていない滝", "place_id": "t:2", "lat": 35.5, "lon": 139.0}]
        self.b["fallback"]["text"] = "見頃に向かう場所を選びました。\n対象の日は11/14・11/15です。\n\n今回のおすすめ\n① 試験の渓谷(試験町) 約40km\n・今の状況は見頃(11/9時点、試験町観光協会)\n\n出典\nhttps://example.org/a\n\n写真つきのページにもできます。\n"
        PT.assign(self.b)
        GB.save(self.b, self.env)

    def tearDown(self):
        self.tmp.cleanup()

    def page(self, simple=True):
        GV.remember_final(self.b["fallback"]["text"], self.b["question"], self.b["id"], G75.NOW, self.env, simple=simple)
        r = self.GAP.make(self.GAP.load_last(G75.NOW, self.env), G75.NOW, self.env, fetch=False)
        from pathlib import Path
        return r, Path(r["path"]).read_text(encoding="utf-8")

    def test_the_third_failure_is_remembered_as_simple(self):
        for _ in range(3):
            r = GV.run("試験の渓谷は今、落葉しています。[F099]" + G75.PLACES, self.b["id"], now=G75.NOW, env=self.env)
        self.assertEqual(r["status"], "FALLBACK")
        self.assertTrue(self.GAP.load_last(G75.NOW, self.env)["simple"])
        GV.run("試験の渓谷は11/9時点で見頃です。[F001]" + G75.PLACES, self.b["id"], now=G75.NOW, env=self.env)
        self.assertNotIn("simple", self.GAP.load_last(G75.NOW, self.env))

    def test_the_note_is_under_the_conclusion_and_in_the_reply(self):
        r, h = self.page()
        self.assertTrue(r["check"]["ok"], r["check"])
        self.assertLess(h.index("見頃に向かう場所を選びました。"), h.index(self.note))
        self.assertLess(h.index(self.note), h.index("対象の日は"))
        self.assertIn(self.GAP.cfg()["simple"]["stderr"], r["notes"])
        t = self.GAP.page_reply(None, G75.NOW, self.env)
        self.assertEqual(t.count(self.note), 1)
        self.assertTrue(self.GAP.accepts_reply(t, G75.NOW, self.env))
        self.assertNotIn("写真つきのページにもできます", h)
        for w in ("控え", "検査", "照合"):
            self.assertNotIn(w, h)
            self.assertNotIn(w, t)

    def test_long_source_urls_wrap(self):
        self.assertIn("main a { overflow-wrap: anywhere; }", self.page()[1])

    def test_the_radar_has_only_the_places_in_the_answer(self):
        import re
        _r, h = self.page()
        self.assertEqual(re.findall(r'class="mk"[^>]*data-n="([^"]+)"', h), ["試験の渓谷"])
        self.assertIn(".radar {", h)

    def test_no_radar_when_the_numbers_do_not_pass(self):
        import unittest.mock
        with unittest.mock.patch("ikimonobiyori.page_tiers.radar_sources", return_value={}):
            r, h = self.page()
        self.assertNotIn('class="mk"', h)
        self.assertIn(self.GAP.cfg()["simple"]["radar_dropped"], r["notes"])
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_a_passed_answer_has_no_note(self):
        r, h = self.page(simple=False)
        self.assertNotIn(self.note, h)
        self.assertNotIn(self.note, self.GAP.page_reply(None, G75.NOW, self.env))


class StaleRecords(unittest.TestCase):
    """第2部: 古い記録のまま答えた件(読み直しの順番・野鳥の枠・同じページの古い記録・新しい記事)。場所の名前は例。"""
    KAMAKURA = "https://www.trip-kamakura.com/advertisement/detail.php?id=158"

    def setUp(self):
        from datetime import datetime, timedelta, timezone
        self.now = datetime(2026, 12, 25, 7, 20, tzinfo=timezone(timedelta(hours=9)))
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}

    def tearDown(self):
        self.tmp.cleanup()

    def rec(self, subject, name, day, url, state="試験の状態は見頃", read="2026-12-20", **kw):
        from datetime import datetime
        from ikimonobiyori import observations as O
        r = O.record([{"subject": subject, "name": name, "state": state, "state_date": day, "url": url, "publisher": "試験の発行元", "source_class": "official",
                       "basis": "page", **kw}], now=datetime.fromisoformat(read + "T08:00:00+09:00"), env=self.env)
        self.assertFalse(r["rejected"], r["rejected"])

    def targets(self, cands, **kw):
        from ikimonobiyori import brief_refresh as BR
        return BR.targets("試験の質問", cands, now=self.now, env=self.env, **{"max_pages": 50, **kw})

    def test_a_page_is_linked_by_its_own_records_and_counted_once(self):
        """台帳の covers に名前が無くても、そのページから記録した場所なら読み直す。多くの場所があっても 1 ページ。"""
        cands = [{"name": "浄智寺", "subject": "autumn_leaves", "rank": 1, "chosen": True}, {"name": "円覚寺", "subject": "autumn_leaves", "rank": 2}]
        self.assertEqual([x for x in self.targets(cands[:1]) if x["url"] == self.KAMAKURA], [])
        for n, d in (("浄智寺", "2026-12-03"), ("円覚寺", "2026-12-04")):
            self.rec("autumn_leaves", n, d, self.KAMAKURA)
        got = [x for x in self.targets(cands) if x["url"] == self.KAMAKURA]
        self.assertEqual([x["name"] for x in got], ["浄智寺"])

    def test_chosen_places_with_old_records_come_first(self):
        base = [{"name": "花菜ガーデン", "subject": "flowers", "rank": 1}, {"name": "県立相模原公園", "subject": "flowers", "rank": 2},
                {"name": "浄智寺", "subject": "autumn_leaves", "rank": 9, "chosen": True}]
        self.rec("autumn_leaves", "浄智寺", "2026-12-03", self.KAMAKURA)
        self.assertEqual(self.targets(base, max_pages=1)[0]["url"], self.KAMAKURA)                 # 順位が後ろでも、選んだ場所の古い記録が先
        self.assertEqual(self.targets(base, max_pages=1, asked_names=["花菜ガーデン"])[0]["name"], "花菜ガーデン")   # 名前を挙げた場所は今までどおり最初
        rows = [{"name": n, "subject": "flowers", "rank": i, "basis": "current", "current_state": "見頃", "current_date": d}
                for i, (n, d) in enumerate((("花菜ガーデン", "2026-12-19"), ("県立相模原公園", "2026-12-10")), 1)]
        from ikimonobiyori import brief_refresh as BR
        for r in rows:
            self.rec("flowers", r["name"], r["current_date"], BR.pages_for([r["name"]], "flowers")[0]["url"])
        got = [x["name"] for x in self.targets(rows) if x["current_date"]]
        self.assertEqual(got, ["県立相模原公園", "花菜ガーデン"])                                  # 同じ段なら記録の古い順

    def test_birds_take_one_slot_per_prefecture_first(self):
        from ikimonobiyori import current_status as CS
        row = lambda sj, n, p: {"subject": sj, "_name": n, "_pref": p}  # noqa: E731
        recs = [row("birds", "長野の湖1", "長野県"), row("birds", "長野の湖2", "長野県"), row("birds", "長野の湖3", "長野県"), row("birds", "千葉の田", "千葉県"),
                row("autumn_leaves", "寺1", "神奈川県"), row("autumn_leaves", "寺2", "神奈川県"), row("autumn_leaves", "寺3", "東京都")]
        OC = {"max_known": 4, "max_known_by_subject": {"value": {"birds": 2, "autumn_leaves": 2}}, "spread_prefectures": {"value": ["birds"]}}
        self.assertEqual([r["_name"] for r in CS.capped_records(recs, OC)], ["長野の湖1", "千葉の田", "寺1", "寺2"])
        OC["spread_last_re"] = CS.open_cfg()["spread_last_re"]                 # 「0羽」は後ろ・県が枠より多ければ近い地域から
        recs = [{**row("birds", "茨城の池", "茨城県"), "state": "白鳥の飛来数 0羽"}, {**row("birds", "新潟の湖", "新潟県"), "state": "白鳥 5,300羽"},
                {**row("birds", "長野の湖", "長野県"), "state": "白鳥 10羽"}, {**row("birds", "千葉の田", "千葉県"), "state": "白鳥 278羽"}]
        self.assertEqual([r["_name"] for r in CS.capped_records(recs, {**OC, "max_known": 2})], ["長野の湖", "千葉の田"])

    def brief(self, q="今週末のおすすめ教えて"):
        with unittest.mock.patch.dict("os.environ", self.env):
            return GB.build(q, now=self.now)

    def test_the_swans_near_home_are_in_the_open_brief(self):
        url = "https://motono-e.inzai.ed.jp/hakucho"
        self.rec("birds", "本埜白鳥の郷", "2026-12-06", url, "白鳥の飛来数が200羽目前", read="2026-12-15", city="印西市", prefecture="千葉県")
        self.rec("birds", "本埜白鳥の郷", "2026-12-16", url, "白鳥の飛来数が278羽", read="2026-12-17", city="印西市", prefecture="千葉県")
        for i in range(8):                                                     # 1 つの県の新しい記録が、野鳥の枠より多い
            self.rec("birds", f"試験の湖{i}", "2026-12-22", "https://www.city.azumino.nagano.jp/x%d" % i, "白鳥が20羽", read="2026-12-23", city="安曇野市", prefecture="長野県")
        d = self.brief()
        o = d["current_status"]["open"]
        self.assertEqual([k["state_date"] for k in o["known"] if k["name"] == "本埜白鳥の郷"], ["2026-12-16"])
        self.assertNotIn("本埜白鳥の郷", [k["name"] for k in o["earlier"]])
        self.assertIn(url, [p["url"] for p in d["refresh_pages"]])             # あとから足した場所のページも読み直す
        self.assertLessEqual(len(d["refresh_pages"]), 5)

    def test_an_older_record_of_the_same_page_is_not_shown_as_earlier(self):
        """上限で外れても、同じページに新しい記録があれば「少し前の様子」に古い記録を出さない。"""
        from ikimonobiyori import current_status as CS
        self.rec("birds", "本埜白鳥の郷", "2026-12-06", "https://motono-e.inzai.ed.jp/hakucho", "白鳥の飛来数が200羽目前", read="2026-12-15")
        self.rec("birds", "本埜白鳥の郷", "2026-12-16", "https://motono-e.inzai.ed.jp/hakucho", "白鳥の飛来数が278羽", read="2026-12-17")
        with unittest.mock.patch.object(CS, "capped_records", lambda recs, OC: []):
            o = self.brief()["current_status"]["open"]
        self.assertNotIn("本埜白鳥の郷", [k["name"] for k in o["known"] + o["earlier"]])

    def test_a_new_post_counts_as_changed(self):
        from ikimonobiyori import auto_refresh as AU
        recs = [{"state": "白鳥が一気に278羽に", "state_date": "2026-12-16"}]
        old = "一気に278羽に！\n2026年12月16日 13時00分\n白鳥が一気に278羽に"
        self.assertEqual(AU.new_posts(old, recs, "2026-12-17T03:59:48+09:00", self.now), [])
        new = "新しい記事\n2026年12月24日 08時00分\n本文\n" + old
        self.assertEqual(AU.new_posts(new, recs, "2026-12-17T03:59:48+09:00", self.now), ["2026-12-24"])
        self.assertEqual(AU.new_posts(new, recs, "2026-12-25T07:00:00+09:00", self.now), [])         # 読んだあとに増えていない
        self.assertEqual(AU.new_posts("浄智寺\n12月23日撮影", recs, "2026-12-19T10:00:00+09:00", self.now), ["2026-12-23"])
        self.assertEqual(AU.new_posts("12月31日撮影 / 12月26日に催し", recs, "2026-12-19T10:00:00+09:00", self.now), [])   # 先の日付は去年・催しの日付は数えない


if __name__ == "__main__":
    unittest.main()
