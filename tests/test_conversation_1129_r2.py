"""返事の反映2(2026-11-29): 本人が試したときに見つかった 5 点の直し。通信しない。材料はすべて作り物。
1 途中の文(「下書きを直しています」)を書かない・2 予告の 1 行(検索なし 1 分半・続けての質問も)・
3 場所の行に今年の現況の状態を書く・4 見られる根拠のない場所を場所の一覧に入れない・5 開いた質問は毎回広く探す。"""
import copy
import os
import tempfile
import unittest
from datetime import timedelta
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import current_status as CS
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_verify as GV
from ikimonobiyori import observations as O

from test_open_question import NOW, Q, RECS, _on

FOOT = "\n[場所]\n記録: 試験の庭園(作り物)\n知識: なし\n"


def _fact(i, kind, place, content, state=None, states=(), dates=()):
    f = {"id": i, "kind": kind, "kind_label": kind, "place": place, "content": content, "source": "試験の運営者(作り物)",
         "source_class": "official", "url": f"https://garden-test.example.jp/{i}", "observed": "2026-11-28",
         "values": {"dates": list(dates), "years": [], "months": ["11"] if dates else [], "jun": [], "times": [], "money": [], "phones": [],
                    "urls": [], "states": list(states), "people": []}}
    if state is not None:
        f["fields"] = {"state": state}
    return f


BRIEF = {"id": "bTEST-r2", "question": "神奈川で紅葉が見られるところを教えて", "route": "plan", "dates": {}, "candidates": [],
         "facts": [_fact("F001", "current", "試験の庭園(作り物)", "試験の庭園(作り物): 見ごろを迎えたモミジの木が増えてきました(11/28時点、試験の運営者(作り物))",
                         state="見ごろを迎えたモミジの木が増えてきました", states=["見頃"], dates=["11/28"]),
                   _fact("F002", "current", "試験のばら園(作り物)", "試験のばら園(作り物): バラ89種開花(11/28時点)", state="バラ89種開花", states=["開花"], dates=["11/28"]),
                   _fact("F003", "current", "試験の水辺(作り物)", "試験の水辺(作り物): 水辺では冬鳥たちの姿が増えてきました(11/28時点)",
                         state="水辺では冬鳥たちの姿が増えてきました", dates=["11/28"]),
                   _fact("F004", "safety", "試験の森(作り物)", "試験の森(作り物): 行く前に(公式の案内): 歩道の一部が通行止め(11/28時点の案内)", dates=["11/28"]),
                   _fact("F005", "typical", "試験の森(作り物)", "試験の森(作り物): 例年 11月下旬〜12月上旬(試験の運営者(作り物))"),
                   _fact("F006", "other", "試験の森(作り物)", "試験の森(作り物): 今年の状況は確認できていません"),
                   _fact("F007", "facility", "試験の庭園(作り物)", "試験の庭園(作り物): 開園は9:00〜17:00")],
         "cards": [], "seasonal_obs": []}


def errs(text, brief=BRIEF):
    c = GB.cfg()
    parsed = GV.parse_draft(text + FOOT, c)
    return GV.place_line_errors(parsed, GV.sentences(parsed["body"], c), brief, c)


def codes(text, brief=BRIEF):
    return [e["code"] for e in errs(text, brief)]


class PlaceLineState(unittest.TestCase):
    """3: 場所の行が今年の現況の事実を印にしているなら、その状態を行に書く(最初の文に書いていても)。"""

    def test_source_only_line_fails(self):
        text = ("神奈川の紅葉なら試験の庭園です。見ごろを迎えたモミジの木が増えてきました。[F001]\n\n## 見頃の名所\n"
                "- **試験の庭園(作り物)**(横浜から直線で約6km): 11月28日時点の試験の運営者の発表です。[F001] 開園は9:00〜17:00です。[F007]\n")
        e = errs(text)
        self.assertEqual([x["code"] for x in e], ["place_line_state_missing"])
        self.assertIn("見ごろを迎えたモミジの木が増えてきました", e[0]["fix"])

    def test_line_with_state_passes(self):
        text = "## 見頃の名所\n- **試験の庭園(作り物)**: 11月28日時点で、見ごろを迎えたモミジの木が増えてきました。[F001]\n"
        self.assertEqual(codes(text), [])

    def test_same_state_other_words(self):
        # 事実の「開花」を、行で「咲いて」と書いても通る(状態の語の言い換えの組 place_line.state_same)
        self.assertEqual(codes("- **試験のばら園(作り物)**: 11月28日時点では、バラが89種咲いていました。[F002]\n"), [])

    def test_fact_without_state_words_uses_tokens(self):
        self.assertEqual(codes("- **試験の水辺(作り物)**: 11月28日時点で、冬鳥の姿が増えてきたと伝えています。[F003]\n"), [])
        self.assertEqual(codes("- **試験の水辺(作り物)**: 11月28日時点の発表です。[F003]\n"), ["place_line_state_missing"])

    def test_opening_sentence_not_checked(self):
        self.assertEqual(codes("試験の庭園(作り物)は11月28日時点の発表です。[F001]\n"), [])

    def test_in_verify(self):
        text = "## 見頃の名所\n- **試験の庭園(作り物)**: 11月28日時点の試験の運営者の発表です。[F001]\n"
        self.assertIn("place_line_state_missing", [e["code"] for e in GV.check(text + FOOT, BRIEF)["errors"]])


class PlaceLineEvidence(unittest.TestCase):
    """4: 場所の一覧の行には、聞かれた対象が見られる根拠の印が要る。通行止め・休園・施設の案内だけの場所は「## 注意」へ。"""

    def test_closure_only_line_fails(self):
        e = errs("## 鳥\n- **試験の森(作り物)**(直線で約19km): 歩道の一部が通行止めになっています。[F004]\n")
        self.assertEqual([x["code"] for x in e], ["place_line_no_evidence"])
        self.assertIn("「## 注意」", e[0]["fix"])
        self.assertIn("F005", e[0]["fix"])                       # この場所の見られる根拠の事実を示す
        self.assertNotIn("F006", e[0]["fix"])                    # 「確認できていません」の事実は根拠にしない

    def test_facility_only_line_fails(self):
        self.assertEqual(codes("## 紅葉\n- **試験の庭園(作り物)**: 開園は9:00〜17:00です。[F007]\n"), ["place_line_no_evidence"])

    def test_not_confirmed_fact_is_not_evidence(self):
        text = "## 鳥\n- **試験の森(作り物)**: 今年の状況は確認できていません。[F006] 歩道の一部が通行止めになっています。[F004]\n"
        self.assertEqual(codes(text), ["place_line_no_evidence"])

    def test_closure_in_caution_section_passes(self):
        self.assertEqual(codes("## 注意\n- **試験の森(作り物)**: 歩道の一部が通行止めになっています。[F004]\n"), [])
        self.assertEqual(codes("## 注意\n試験の森(作り物)は、歩道の一部が通行止めになっています。[F004]\n"), [])

    def test_with_evidence_passes(self):
        text = "## 紅葉\n- **試験の森(作り物)**: 例年は11月下旬〜12月上旬が見頃です。[F005] 歩道の一部が通行止めになっています。[F004]\n"
        self.assertEqual(codes(text), [])

    def test_rules_in_brief(self):
        rules = " ".join(GB.cfg()["rules"])
        self.assertIn("日付と発行元だけの行", rules)
        self.assertIn("「## 注意」に書く", rules)


class NoInterimText(unittest.TestCase):
    """1: 照合の不合格のあとに「下書きを直しています(あと1分ほど)」のような文を書かない。"""

    def test_fail_report_says_write_nothing(self):
        res = {"status": "FAIL", "checked": 3, "marked": 1, "attempt": 1, "errors": [], "warnings": []}
        rep = GV.report(res)
        note = GB.cfg()["notice"]["fail_note"]
        self.assertTrue(rep.rstrip().endswith(note))
        self.assertIn("利用者への文は書かずに", note)
        self.assertNotIn(note, GV.report(dict(res, status="PASS")))

    def test_rule_in_brief(self):
        self.assertIn("「下書きを直しています」のような文を書かない", " ".join(GB.cfg()["rules"]))

    def test_step_lines_point_to_the_one_notice(self):
        c = GB.cfg()
        for lines in (c["current_status"]["research"]["step_lines"], c["current_status"]["open"]["step_lines"]):
            text = " ".join(lines)
            self.assertNotIn("分ほどかかります", text)        # 予告の文は資料の先頭の 1 行だけ(別の予告を足さない)
            self.assertIn("「予告」の行", text)


class Notice(unittest.TestCase):
    """2: 予告の 1 行は資料の先頭に出る。検索ありは 3 分、検索なしは 1 分半(1:07〜1:37 の 4 回)。続けての質問(--prev)にも出る。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="ikimono-r2-notice-")
        GB._HOSTS = None
        cls.env = mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": cls.tmp.name})
        cls.env.start()
        with mock.patch.object(GB, "cfg", _on):
            O.record(RECS, now=NOW - timedelta(hours=1))
            cls.first = GB.build(Q, now=NOW)
            GB.save(cls.first)
            cls.know = GB.build("神奈川で紅葉が見られるところを教えて", now=NOW, prev=cls.first["id"])
            CS.note_searched(cls.first["id"], cls.first["current_status"]["open"]["where"], found=True, now=NOW + timedelta(minutes=3))
            cls.rebuilt = GB.build(Q, now=NOW + timedelta(minutes=5))
            cls.next_morning = GB.build(Q, now=NOW + timedelta(hours=8))
            cls.md = {k: GB.render_md(getattr(cls, k)) for k in ("first", "know", "rebuilt", "next_morning")}
        GB._HOSTS = None

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        GB._HOSTS = None
        cls.tmp.cleanup()

    def test_texts(self):
        t = GB.cfg()["notice"]["texts"]
        self.assertEqual(t["search"], "公式ページで広く調べてから答えます。3 分ほどかかります。")
        self.assertEqual(t["local"], "手元の情報で答えます。1 分半ほどかかります。")

    def test_search_notice_on_first_brief(self):
        # 2026-12-03 利用者の決定 1: 「読み直したページ」が無く「調べる」だけの資料では、検索の前に予告を出す(JSON の notice は今までどおり)
        self.assertEqual(self.first["research"]["notice"]["kind"], "search")
        self.assertEqual(self.first["research"]["notice"]["text"], "公式ページで広く調べてから答えます。3 分ほどかかります。")
        head = self.md["first"].split("## ")[0]
        self.assertIn("- 予告(", head)                           # 資料の先頭(最初の節より前)
        self.assertIn("「公式ページで広く調べてから答えます。3 分ほどかかります。」", head)
        self.assertNotIn("まだ出さない", head)

    def test_followup_gets_notice(self):
        # 続けての質問(--prev)の資料にも、先頭に予告の行が出る(2026-11-29 の 2・3 問目は予告が無かった)
        self.assertTrue(self.know.get("previous"))
        self.assertIn(self.know["research"]["notice"]["kind"], ("search", "local"))
        self.assertIn("- 予告(", self.md["know"].split("## ")[0])    # 2026-12-03 利用者の決定 1: 「調べる」だけなら予告の行(読み直しは build では付かない)

    def test_no_targets_gives_local_notice(self):
        with mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": self.tmp.name + "/empty"}):
            n = GB.answer_notice("試験の質問(作り物)", [], NOW)
        self.assertEqual(n, {"kind": "local", "text": "手元の情報で答えます。1 分半ほどかかります。"})
        doc = {"research": {"notice": n}}
        self.assertIn("「手元の情報で答えます。1 分半ほどかかります。」", GB.notice_md_line(doc)[0])

    def test_rebuilt_brief_says_already_given(self):
        # 2026-12-03 利用者の決定 1・2: 検索の前の資料(first)で予告を出したので、調べたあとに作り直した資料では出さない(1 つの質問で 1 回)
        self.assertEqual(self.rebuilt["research"]["notice"]["kind"], "rebuilt")
        self.assertTrue(self.rebuilt["research"]["notice"]["given"])
        head = self.md["rebuilt"].split("## ")[0]
        self.assertIn(GB.cfg()["notice"]["given_line"], head)
        self.assertNotIn("分ほどかかります", head)
        self.assertIsNone(GB.notice_text(self.rebuilt))
        # 予告をまだ出していない流れ(読み直したページがあって検索の前に出せなかった)なら、調べた結果の文で 1 回だけ出す
        doc = {"research": {"targets": [], "notice": dict(self.rebuilt["research"]["notice"], given=False)}}
        line = GB.notice_md_line(doc)[0]
        self.assertIn("- 予告(利用者への文。この質問で 1 回だけ): 調べたあとに作り直した資料。", line)
        self.assertIn("「調べた結果をまとめて答えます。1 分半ほどかかります。」", line)


class OpenQuestionEveryTime(unittest.TestCase):
    """5: 本人の決定(2026-11-28)「開いた質問でも毎回 Web を広く探す」。前の晩に同じ質問で調べていても、次の朝はまた広く探す。
    調べた印を数えるのは同じ答えの流れ(current_status.open.once_minutes。仮の値 30 分)の中だけ。名指しの質問の 24 時間は変えない。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="ikimono-r2-open-")
        GB._HOSTS = None
        cls.env = mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": cls.tmp.name})
        cls.env.start()
        with mock.patch.object(GB, "cfg", _on):
            O.record(RECS, now=NOW - timedelta(hours=1))
            cls.night = GB.build(Q, now=NOW)
            GB.save(cls.night)
            cls.where = cls.night["current_status"]["open"]["where"]
            CS.note_searched(cls.night["id"], cls.where, found=True, now=NOW + timedelta(minutes=3))
            cls.rebuilt = GB.build(Q, now=NOW + timedelta(minutes=10))
            cls.morning = GB.build(Q, now=NOW + timedelta(hours=7))
        GB._HOSTS = None

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        GB._HOSTS = None
        cls.tmp.cleanup()

    @staticmethod
    def open_targets(doc):
        return [t for t in doc["research"]["targets"] if t.get("kind") == "open_breadth"]

    def test_value_in_yaml(self):
        v = GB.cfg()["current_status"]["open"]["once_minutes"]
        self.assertTrue(v["provisional"])
        self.assertEqual(CS.open_once_hours(), v["value"] / 60)

    def test_first_time_searches(self):
        self.assertEqual(len(self.open_targets(self.night)), 1)

    def test_rebuilt_in_the_same_flow_does_not_search_again(self):
        self.assertFalse(self.open_targets(self.rebuilt))
        self.assertTrue(self.rebuilt["current_status"]["open"]["searched"]["found"])

    def test_next_morning_searches_again(self):
        self.assertEqual(len(self.open_targets(self.morning)), 1)
        self.assertIsNone(self.morning["current_status"]["open"]["searched"])
        self.assertIn("## 調べる", GB.render_md(self.morning))
        self.assertNotIn(GB.cfg()["research"]["done_line"], self.morning["missing"])

    def test_named_window_unchanged(self):
        self.assertEqual(GB.cfg()["research"]["once_hours"], 24)
        self.assertTrue(CS.searched_for(Q, self.where, NOW + timedelta(hours=7)))          # 名指しの質問の部品(既定)は 24 時間のまま
        self.assertIsNone(CS.searched_for(Q, self.where, NOW + timedelta(hours=7), hours=CS.open_once_hours()))


if __name__ == "__main__":
    unittest.main()
