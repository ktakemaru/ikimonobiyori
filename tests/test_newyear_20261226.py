"""年末年始の仕上げ(指示書 biyori-newyear-instructions-20261226)。通信しない。"""
import unittest
from datetime import date
import helpers as H  # noqa: F401  (通信禁止)
from ikimonobiyori import answer_plan as AP, closures as C, event_picks as EP, guide_brief as GB, guide_verify as GV, observations as O, page_tiers as PT


def D(*a):
    return date(*a)


SPOTS = {s["id"]: s for s in O.load_spots()["spots"]} if hasattr(O, "load_spots") else PT._spots()


class ClosedDaysData(unittest.TestCase):
    """第1部: 足した休園日。"""

    def spot(self, **k):
        return next(s for s in SPOTS.values() if s.get("closed") and all(s.get(a) == b for a, b in k.items()))

    def test_year_written_only_that_year(self):
        t = "2026年12月26日～2026年12月31日"                                                  # 三溪園の書き方(データは毎年 12 月に書き直すので、ここでは文を直接見る)
        self.assertTrue(C.parse(self.spot(name="三溪園")["closed"]["text"])["rules"])
        for d in range(26, 32):
            self.assertIs(C.evaluate(t, D(2026, 12, d))["closed"], True)
        self.assertIs(C.evaluate(t, D(2026, 12, 25))["closed"], False)
        self.assertIs(C.evaluate(t, D(2027, 1, 1))["closed"], False)
        self.assertIs(C.evaluate(t, D(2027, 12, 26))["closed"], False)                     # 年が書いてあれば、その年だけ

    def test_center_only_closures_keep_the_place(self):
        for pid in ("obs-yacho-0010", "obs-yacho-0008"):
            s = SPOTS[pid]
            r = {"name": s["name"], "prefecture": s["prefecture"], "subject": "birds", "place_id": "ikimonobiyori:" + pid, "outlook": "見頃中の見込み", "basis": "typical"}
            rule = next(x for x in C.parse(s["closed"]["text"])["rules"] if x["kind"] == "range")
            y = rule["year"]
            a, b = D(y, *rule["start"]), D(y + (rule["end"] < rule["start"]), *rule["end"])
            self.assertEqual(PT.tier_of(r, [], a, PT.policy(), last=b)[0], "typical", s["name"])
            row = {"name": s["name"], "closed": s["closed"], "closed_on": O.closed_on(s, [a, b])}
            self.assertTrue(all(x["closed"] is True for x in row["closed_on"]))              # センターは休み
            self.assertTrue(AP._facility_only(row))                                          # 場所は休みにしない(計画でも外さない)
        self.assertFalse(AP._facility_only({"closed": {"text": "毎週月曜"}}))
        self.assertFalse(AP._facility_only({}))

    def test_kitamoto_hours_in_new_year(self):
        s = SPOTS["obs-yacho-0008"]
        self.assertIn("時まで", s["hours"]["text"])
        self.assertEqual([x["closed"] for x in O.closed_on({"name": "北本", "closed": {"text": "埼玉県自然学習センターは2026年12月31日～2027年1月1日"}}, [D(2027, 1, 1), D(2027, 1, 2), D(2027, 1, 3)])],
                         [True, False, False])


class NewYearEvents(unittest.TestCase):
    """第2部: 北本の年始の行事。"""

    def pick(self, a, b, today=D(2026, 12, 26)):
        return EP.select({"periods": [(a, b)]}, today, EP.cfg())

    def test_postcards_are_offered_and_resting_programs_are_not(self):
        rows = self.pick("2027-01-02", "2027-01-03")
        titles = [r["events"][0]["title"] for r in rows if r["facility"]["id"] == "kitamoto-events"]
        self.assertEqual(titles, ["お年玉企画! オリジナルポストカードプレゼント"])
        from ikimonobiyori import event_index as EI
        on = [e["title"] for e in EI.build(D(2026, 12, 26))["events"] if e["facility"] == "kitamoto-events"
              and (e.get("date") or e["start"]) <= "2027-01-03" and (e.get("date") or e["end"]) >= "2027-01-02"]
        self.assertEqual(on, titles)                                                          # 休みの定例自然かんさつ会・しぜん工作教室は無い

    def test_line_uses_the_kind_and_observation_lines_do_not_change(self):
        L = EP.cfg()["line"]
        got = L.format(facility="ア", kind="観察会", title="イ", when="ウ", target="", signup="エ")
        self.assertEqual(got, "アの観察会「イ」: ウ。エ。")
        self.assertIn("アのイベント「イ」", L.format(facility="ア", kind="イベント", title="イ", when="ウ", target="", signup="エ"))

    def test_nickname_is_the_same_place(self):
        self.assertEqual(O.place_alias_table()["三井金属北本自然観察公園"], "北本自然観察公園")
        self.assertEqual(O.place_alias_keys()[O._key("三井金属北本自然観察公園")], O._key("北本自然観察公園"))


def fact(fid, place, state, observed="2026-12-24", kind="current", subject=None, source="試験の協会", content=None, **fl):
    return {"id": fid, "kind": kind, "place": place, "content": content or f"{place}: {state}", "source": source, "source_class": "official", "url": "https://example.org/x",
            "observed": observed, "read_at": "2026-12-24T10:00:00+09:00", "subject": subject, "fields": {"state": state, **fl} if kind == "current" else {}}


def cand(name, subject, tier="this_year", **k):
    return {"name": name, "subject": subject, "page_tier": tier, "place_id": f"ikimonobiyori:{subject}-{name}", "city": "甲市", "prefecture": "試験県", "current_state": "状態不明",
            "current_date": "2026-12-24", "lat": 35.6, "lon": 139.8, **k}


class RadarMarks(unittest.TestCase):
    """第6部: マークの種類は答えの節、様子の文は答えのその行が引いた事実から。合成の場所だけを使う。"""

    def plan(self, cands, facts, draft, names):
        """資料と下書きを一時の置き場に書き、合格した答えのページと同じ道筋(_tier_plan)で計画を作る。"""
        import json
        import tempfile
        from pathlib import Path
        from ikimonobiyori import guide_answer_page as GAP, guide_verify as GV
        b = {"id": "b20261226-test0001", "dates": {"today": "2026-12-26", "periods": [["2026-12-26", "2026-12-27"]]}, "candidates": cands, "facts": facts,
             "page_tiers": {"max_places": 8, "max_species": 4, "shown": [], "more": [], "hidden": [], "notices": [], "first_day": "2026-12-26",
                            "status": {}, "status_by_id": {}}}
        for r in cands:                                                    # 資料と同じ形: いちばん新しい現況(対象は見ない)
            st = PT._status_from(PT.facts_for(r, cands, facts))
            if st:
                b["page_tiers"]["status_by_id"][r["place_id"]] = st
        with tempfile.TemporaryDirectory() as td:
            env = {"IKIMONOBIYORI_DATA_DIR": td}
            d = GB.brief_dir(env)
            Path(d).mkdir(parents=True)
            (d / f"{b['id']}.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            (d / f"{b['id']}.draft-1.md").write_text("## 花\n\n- 別の下書き。[F009]\n", encoding="utf-8")
            (d / f"{b['id']}.draft-2.md").write_text(draft, encoding="utf-8")
            text = GV.strip_markers(draft.splitlines())
            return GAP._tier_plan({"brief": b["id"], "text": text}, {"items": {str(i): {"name": n} for i, n in enumerate(names)}}, env)

    def up(self, got):
        return {x["name"]: x for x in got["upper"]}

    def page_errors(self, got):
        from ikimonobiyori import radar as RD
        html, _m = RD.build([dict(u, species="") for u in got["upper"]], None)
        return RD.check(html, got["radar_src"])

    def test_mark_follows_the_section_of_the_answer(self):
        # 節の対象と同じ候補が 2 つ目にあるとき
        got = self.plan([cand("試験寺", "autumn_leaves"), cand("試験寺", "flowers")],
                        [fact("F001", "試験寺", "各所で見頃", subject="autumn_leaves"), fact("F002", "試験寺", "ロウバイが咲いている", "2026-12-23", subject="flowers")],
                        "結論。\n\n## 花\n\n- **試験寺**(甲市) — ロウバイが咲いています。[F002]\n", ["試験寺"])
        u = self.up(got)["試験寺"]
        self.assertEqual((u["subject"], u["key"]), ("flowers", "ikimonobiyori:flowers-試験寺"))
        self.assertTrue(u["state"].startswith("ロウバイが咲いている("), u["state"])
        self.assertEqual(self.page_errors(got), [])
        # 節の対象の候補が無いとき: 種類は節に合わせる
        got = self.plan([cand("試験御苑", "flowers")],
                        [fact("F001", "試験御苑", "カエデの紅葉は見頃", subject="autumn_leaves"), fact("F002", "試験御苑", "サザンカが見頃", "2026-12-25", subject="flowers")],
                        "結論。\n\n## 紅葉\n\n- **試験御苑**(甲市) — カエデの紅葉は見頃です。[F001] サザンカも見頃です。[F002]\n", ["試験御苑"])
        u = self.up(got)["試験御苑"]
        self.assertEqual(u["subject"], "autumn_leaves")
        self.assertTrue(u["state"].startswith("カエデの紅葉は見頃(12月24日時点"), u["state"])
        self.assertEqual(self.page_errors(got), [])

    def test_showable_row_wins_over_a_hidden_row_of_the_same_subject(self):
        got = self.plan([cand("試験山", "autumn_leaves", "hidden"), cand("試験山", "flowers", "typical", current_state=None)], [],
                        "結論。\n\n## 紅葉\n\n- **試験山**(甲市) — 山です。\n", ["試験山"])
        self.assertEqual(got["hidden_named"], [])
        self.assertEqual(self.up(got)["試験山"]["subject"], "autumn_leaves")

    def test_text_of_the_mark_is_what_the_line_cited(self):
        # 例年: 別の対象の例年の時期を書かない
        rows = [cand("試験山", "flowers", "typical", current_state=None), cand("試験山", "autumn_leaves", "hidden")]
        facts = [fact("F001", "試験山", None, None, "typical", content="試験山: 例年 11月中旬～12月上旬"),
                 fact("F002", "試験山", None, None, "typical", content="試験山: 氷の花は例年 12月中旬〜2月。冷え込んだ朝だけ")]
        got = self.plan(rows, facts, "結論。\n\n## 花\n\n- **試験山**(甲市) — 氷の花は例年12月中旬から2月です。[F002]\n", ["試験山"])
        self.assertIn("12月中旬〜2月", self.up(got)["試験山"]["state"])
        self.assertNotIn("11月", self.up(got)["試験山"]["state"])
        self.assertEqual(self.page_errors(got), [])
        # 印が無いとき: 対象の分からない例年の事実は、対象の違う候補がある場所では使わない(名前と種だけ)
        got = self.plan(rows, facts, "結論。\n\n## 花\n\n- **試験山**(甲市) — 冬の山です。\n", ["試験山"])
        self.assertEqual(self.up(got)["試験山"]["state"], "")
        # 今年: 同じ場所の別の花の記録ではなく、引いた記録
        row = [cand("試験公園", "flowers", current_state="見頃前")]
        facts = [fact("F001", "試験公園", "咲き始め", "2026-12-25", subject="flowers", content="試験公園(温室): チューリップ: 咲き始め", part="温室"),
                 fact("F002", "試験公園", "ロウバイが咲いています", "2026-12-24", subject="flowers", content="試験公園(里): ロウバイが咲いています", part="里")]
        got = self.plan(row, facts, "結論。\n\n## 花\n\n- **試験公園**(甲市) — ロウバイが咲いています。[F002]\n", ["試験公園"])
        self.assertEqual(self.up(got)["試験公園"]["state"], "ロウバイが咲いています(12月24日時点・試験の協会)")
        self.assertEqual(self.page_errors(got), [])
        # 印が無くても、文に書いた種と違う種の記録は使わない
        got = self.plan(row, [facts[0]], "結論。\n\n## 花\n\n- **試験公園**(甲市) — ロウバイが咲いています。\n", ["試験公園"])
        self.assertNotIn("咲き始め", self.up(got)["試験公園"]["state"])

    def test_numbers_of_another_place_still_fail(self):
        from ikimonobiyori import radar as RD
        got = self.plan([cand("甲の池", "birds"), cand("乙の池", "birds")], [fact("F001", "甲の池", "カモが86羽"), fact("F002", "乙の池", "カモが278羽")],
                        "結論。\n\n## 野鳥\n\n- **甲の池**(甲市) — カモが86羽です。[F001][F002]\n- **乙の池**(甲市) — カモが278羽です。[F002]\n", ["甲の池", "乙の池"])
        self.assertEqual(self.page_errors(got), [])
        self.assertIn("86羽", self.up(got)["甲の池"]["state"])
        bad = [dict(u, species="", state="カモが278羽") if u["name"] == "甲の池" else dict(u, species="") for u in got["upper"]]
        self.assertEqual([e["number"] for e in RD.check(RD.build(bad, None)[0], got["radar_src"])], ["278"])

    def test_long_state_ends_at_a_sentence(self):
        long_ = "本日は朝の冷え込みにより、氷の花を観察できました。早朝の開園を予定しています(期間: 12月24日〜27日)。開園の前でもフェンスの外から見られる場所があります。係の案内に従ってください。"
        mx = O.load_policy()["record"]["max_raw_chars"]["value"]
        cut = "本日は朝の冷え込みにより、氷の花を観察できました。早朝の開園を予定しています(期間: 12月24日〜27日)。"
        rec = O.make_record({"subject": "flowers", "state": long_, "url": "https://example.org/x"}, O.load_policy(), __import__("datetime").datetime(2026, 12, 24))
        self.assertEqual(rec["state"], cut + "…")
        self.assertLessEqual(len(rec["state"]), mx)
        # 前に途中で切れたまま残っている記録(ちょうど上限の長さ)も、マークの文では文の切れ目まで
        got = self.plan([cand("試験園", "flowers")], [fact("F001", "試験園", long_[:mx], subject="flowers")],
                        "結論。\n\n## 花\n\n- **試験園**(甲市) — 氷の花を観察できました。[F001]\n", ["試験園"])
        self.assertTrue(self.up(got)["試験園"]["state"].startswith(cut + "…("), self.up(got)["試験園"]["state"])
        self.assertEqual(O.make_record({"subject": "flowers", "state": "見頃", "url": "https://example.org/x"}, O.load_policy(), __import__("datetime").datetime(2026, 12, 24))["state"], "見頃")

    def test_no_heading_when_the_lower_tier_has_no_place(self):
        from ikimonobiyori import answer_page as APG, guide_answer_page as GAP
        cands = [cand("試験公園", "flowers"), cand("試験の丘", "flowers", "typical", current_state=None)]
        text = "結論。\n\n## 花\n\n- **試験公園**(甲市) — サザンカが見頃です。[F001]\n\n## 注意\n\n- 足もとに注意してください。\n"
        got = self.plan(cands, [fact("F001", "試験公園", "サザンカが見頃", subject="flowers")], text, ["試験公園"])
        got["lower"], got["more"] = [], ["試験の丘"]                       # 上限まで埋まって、下の段に場所が残らないとき
        got["more_line"] = "ほかに: 試験の丘"
        body = text.replace("[F001]", "")
        plan = {"items": {"2:0": {"name": "試験公園", "meta": "甲市", "body": "サザンカが見頃です。", "species": [], "unread": False, "dup_of": None}}, "rename": {}, "into": {},
                "aside": [], "names": [], "named": [], "words": {}, "unread": [], "extra": {}, "centers": {}, "sections": False}
        page = APG.build({"text": body, "title": "試験", "markdown": True, "places_plan": plan, "tiers": got}, photo_for=lambda *a, **k: None, photo_credit=lambda *a, **k: "", csp="", max_bytes=10 ** 6)
        page = page if isinstance(page, str) else page[0]
        self.assertNotIn("例年の見頃にあたる場所", page)
        self.assertNotIn("例年の目安・今年の様子は未確認", page)
        self.assertIn("ほかに: 試験の丘", page)


class CandidateLines(unittest.TestCase):
    """第3部: 段が「今年の裏づけあり」の候補の行に、食い違う文を残さない(点数・順位・段は変えない)。"""

    def test_reasons_match_the_tier(self):
        from ikimonobiyori import answer_plan
        R, P = answer_plan.load_policy()["reasons"], PT.policy()
        row = lambda tier, why, state=None, outlook="見込みは不明": {"name": "試験園", "subject": "flowers", "rank": 5, "score": 20.5, "chosen": False, "basis": "current", "page_tier": tier,
                                                          "current_state": state, "not_chosen_reason": why, "outlook": outlook, "reasons": []}
        rows = [row("this_year", R["past_expected"], "見頃", "見頃を過ぎている見込み"), row("this_year", R["no_current"], "見頃"), row("this_year", R["no_current"], "状態不明"),
                row("hidden", R["past_expected"], "見頃過ぎ", "見頃を過ぎている見込み"), row("typical", R["no_current"]), row("this_year", R["same_area"], "見頃")]
        before = [{k: v for k, v in r.items() if k != "not_chosen_reason"} for r in rows]
        PT.plain_reasons(rows)
        self.assertEqual([r["not_chosen_reason"] for r in rows],
                         [P["reason_other_season"], P["reason_this_year_known"], P["reason_this_year"], R["past_expected"], R["no_current"], R["same_area"]])
        self.assertEqual([{k: v for k, v in r.items() if k != "not_chosen_reason"} for r in rows], before)
        md = GB._cand_md(rows[0])
        self.assertNotIn("過ぎている見込み", md)
        self.assertIn(P["outlook_other_season"], md)
        self.assertIn("見頃を過ぎている見込み", GB._cand_md(rows[3]))
        self.assertNotIn("現況なし", GB._cand_md(rows[1]))


class LowerTierNotices(unittest.TestCase):
    """第4部: ページが自分で足した場所の、今も有効な公式の通行止めを「注意」に出す。"""

    def setUp(self):
        mk = lambda n, tier="typical", **k: cand(n, "flowers", tier, current_state=None, **k)
        self.cands = [mk("甲の庭"), mk("乙の庭"), mk("丙の庭")]
        self.facts = [fact("F001", "甲の庭", None, None, "typical", subject="flowers", content="甲の庭: 例年 1月上旬〜2月下旬")]

    def safety(self, fid, place, notice, observed="2026-12-20", must=True):
        md = f"{int(observed[5:7])}/{int(observed[8:])}"
        f = fact(fid, place, None, observed, "safety", content=f"{place}: 行く前に(公式の案内): {notice}({md}時点の案内)")
        return {**f, "fields": {"must_attach": True} if must else {}}

    def notices(self, extra, text="結論。\n", cap=1):
        b = {"dates": {"today": "2026-12-26", "periods": [["2027-01-02", "2027-01-03"]]}, "candidates": self.cands, "facts": self.facts + extra,
             "page_tiers": {"max_places": cap, "max_species": 4, "shown": [], "more": [], "hidden": [], "notices": [], "status": {}, "status_by_id": {}}}
        got = PT.page_plan(b, text, [])
        self.assertEqual([r["name"] for r in got["lower"]], ["甲の庭"])
        return got["notices"]

    def test_valid_notice_is_shown_once(self):
        x = self.safety("F002", "甲の庭", "北の道は倒木のため通行止め")
        self.assertEqual(self.notices([x]), ["甲の庭: 北の道は倒木のため通行止め(12月20日時点の公式の案内・試験の協会)"])
        self.assertEqual(self.notices([x], "結論。\n\n## 注意\n\n- 甲の庭は、北の道が通行止めです。\n"), [])       # 答えの文がもう書いている
        self.assertEqual(len(self.notices([x], "結論。\n\n## 注意\n\n- 乙の庭は、道が通行止めです。\n")), 1)

    def test_not_shown(self):
        self.assertEqual(self.notices([self.safety("F002", "乙の庭", "道が通行止め")]), [])                         # 「ほかに」の名前だけの場所・別の場所の案内
        self.assertEqual(self.notices([self.safety("F002", "甲の庭", "道が通行止め", must=False)]), [])              # 今も有効とは言えない案内
        for t in ("北の道は12月25日まで通行止め", "北の道は12/1〜12/28のあいだ通行止め"):                              # 期限が対象の日より前
            self.assertEqual(self.notices([self.safety("F002", "甲の庭", t)]), [], t)
        for t in ("北の道は1月5日まで通行止め", "北の道は12/1〜2/末まで通行止め", "北の道は12/29〜1/3通行止め"):
            self.assertEqual(len(self.notices([self.safety("F002", "甲の庭", t)])), 1, t)


class YearlyReview(unittest.TestCase):
    """第5部: 年つきの休園日で過ぎたものを知らせる(直さない・止めない)。"""

    def test_expired_list(self):
        from ikimonobiyori import closed_dates as CD
        data = [{"name": "甲の庭", "last": "2026-12-31"}, {"name": "乙の庭", "last": "2027-01-04"}]
        names = lambda d: [r["name"] for r in CD.expired(d, data)]
        self.assertEqual(names(D(2026, 12, 31)), [])                             # 最後の日のうちは出さない
        self.assertEqual(names(D(2027, 1, 4)), ["甲の庭"])
        self.assertEqual(names(D(2027, 1, 5)), ["甲の庭", "乙の庭"])
        yearless = {s["name"] for s in SPOTS.values() if s.get("closed") and "年" not in s["closed"]["text"].replace("年末年始", "").replace("翌年", "")}
        self.assertTrue(yearless and not yearless & {r["name"] for r in CD.expired(D(2099, 1, 1))})   # 年の無い決まりは毎年効くので出さない

    def test_only_tells(self):
        import contextlib
        import importlib.util
        import io
        from ikimonobiyori import closed_dates as CD
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(CD.main(["--today", "2027-12-01"]), 0)
        self.assertIn("件", buf.getvalue())
        sp = importlib.util.spec_from_file_location("check_setup_t", PT.__file__.replace("ikimonobiyori" + __import__("os").sep + "page_tiers.py", "tools" + __import__("os").sep + "check_setup.py"))
        m = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(m)
        self.assertEqual(m.closed_dates_row(D(2020, 1, 1))[0], "OK")
        self.assertEqual(m.closed_dates_row(D(2099, 1, 1))[0], "注意")

    def test_every_dated_place_is_in_the_yearly_list(self):
        from pathlib import Path
        from ikimonobiyori import closed_dates as CD
        doc = (Path(PT.__file__).resolve().parent.parent / "docs" / "operations.md").read_text(encoding="utf-8")
        part = doc.split("### 5-1.", 1)[1].split("\n## ", 1)[0]
        self.assertEqual([r["name"] for r in CD.rows() if r["name"] not in part], [])


class DatedHours(unittest.TestCase):
    """第1部: 手元の現況から足した候補にも、年つきの開館時間の事実を足す。"""

    def test_short_hours_reach_the_brief(self):
        class F:                                                             # 資料の事実の入れ物の形だけ
            def __init__(self):
                self.rows = []

            def add(self, kind, content, **k):
                self.rows.append({"id": f"F{len(self.rows) + 1:03d}", "kind": kind, "content": content, **k})
                return self.rows[-1]
        s = {"id": "obs-x", "name": "試験公園", "hours": {"text": "試験センターは2026年12月29日～2027年1月3日は16時まで開館", "url": "https://example.org/x", "publisher": "試験センター"}}
        old = PT._spots
        PT._spots = lambda: {"obs-x": s}
        try:
            got = []
            for a, b in ((D(2027, 1, 2), D(2027, 1, 3)), (D(2027, 1, 9), D(2027, 1, 11))):
                f = F()
                r = {"name": "試験公園", "place_id": "ikimonobiyori:obs-x"}
                GB._add_dated_hours(f, r, a, b)
                GB._add_dated_hours(f, r, a, b)                                  # 2 回目は足さない
                got.append([x["content"] for x in f.rows])
        finally:
            PT._spots = old
        self.assertEqual(got, [["試験公園: 試験センターは2026年12月29日～2027年1月3日は16時まで開館"], []])


class EventTitles(unittest.TestCase):
    """第7部で見つけた直し: 行事の名前の中の「!」と「カード」で、正しい下書きが止まらない。名前の外では今までどおり止める。"""
    T = "お年玉企画! オリジナルポストカードプレゼント"

    def test_title_is_one_sentence(self):
        line = f"- 試験の館「{self.T}」: 1月2日(土)の9時から(事前の申し込みは要りません)。[F080]"
        got = GV.sentences([line], None, [self.T])
        self.assertEqual([(x["ids"], self.T in x["clean"]) for x in got], [(["F080"], True)])
        self.assertEqual(len(GV.sentences([line])), 2)
        self.assertEqual(len(GV.sentences(["見頃です!行きましょう。"], None, [self.T])), 2)

    def test_words_in_title(self):
        code = lambda t, ts: [e["code"] for e in GV.common_errors(t, "来週末のおすすめは", GV.cfg(), ts)]
        self.assertNotIn("internal_word", code(f"「{self.T}」があります。\n", [self.T]))
        self.assertIn("internal_word", code(f"「{self.T}」があります。\n", []))
        self.assertIn("internal_word", code(f"「{self.T}」はカードにあります。\n", [self.T]))

    def test_pick_is_found(self):
        b = {"event_picks": [{"title": self.T, "facility": "試験の館", "when": "1月2日", "signup_text": "", "fact": "F080", "facility_id": "x"}]}
        self.assertEqual(GV.event_titles(b), [self.T])
        body = GV.strip_markers([f"- 試験の館「{self.T}」: 1月2日。[F080]"], GV.cfg(), [self.T])
        self.assertEqual(EP.errors(body, b), [])
        self.assertEqual(len(EP.marks(b, body)), 1)


class RadarNumbersStayIndependent(unittest.TestCase):
    """第6部の直しのあとも、数字の確かめは資料とだけ照らす(ページの作り方が出どころを渡さない)。"""

    def test_sources_come_from_the_brief(self):
        a, b = {"name": "甲の庭", "subject": "flowers", "page_tier": "this_year"}, {"name": "乙の庭", "subject": "flowers", "page_tier": "this_year"}
        brief = {"candidates": [a, b], "page_tiers": {"status": {}}, "facts": [
            {"id": "F001", "kind": "current", "place": "甲の庭", "content": "甲の庭: 梅が 12 輪(12/20時点)", "observed": "2026-12-20", "source": "甲の館"},
            {"id": "F002", "kind": "current", "place": "乙の庭", "content": "乙の庭: 梅が 34 輪(12/21時点)", "observed": "2026-12-21", "source": "乙の館"}]}
        src = PT.radar_sources(brief)
        self.assertIn("12 輪", " ".join(src[PT.mark_key_of(a)]))
        self.assertNotIn("34", " ".join(src[PT.mark_key_of(a)]))
        self.assertFalse(hasattr(PT, "with_used"))


if __name__ == "__main__":
    unittest.main()
