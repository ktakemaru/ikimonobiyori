"""2026-12-03 利用者の決定(night-20261203 の報告の「決めてほしいこと」1・2): 予告の出し方。合成データ(通信しない)。
1. 「読み直したページ」が無く「調べる」だけが残る資料では、検索の前に「公式ページで広く調べてから答えます。3 分ほどかかります。」
   「読み直したページ」があるあいだは、今までどおり「まだ出さない」。
2. 調べたあとに作り直した資料ではじめて出す予告は「調べた結果をまとめて答えます。1 分半ほどかかります。」
予告は 1 つの質問で 1 回まで(コンシェルの docs/wait-notice.md 7 章 決まり 1): 検索の前に出したら、作り直した資料では出さない。"""
import io
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import ask
from ikimonobiyori import current_status as CS
from ikimonobiyori import guide_brief as GB

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 3, 10, 0, tzinfo=JST)
Q = "今週末、ハクチョウが見られる場所は?(作り物)"
PAGE = {"url": "https://example.jp/test-swan/current", "name": "試験の白鳥の沼", "subject": "birds", "result": "changed",
        "publisher": "試験の町", "text_path": "x.txt"}
TARGET = {"kind": "open_breadth"}
SEARCH = "公式ページで広く調べてから答えます。3 分ほどかかります。"
LOCAL = "手元の情報で答えます。1 分半ほどかかります。"
AFTER = "調べた結果をまとめて答えます。1 分半ほどかかります。"


def _notice(kind, **kw):
    return {"kind": kind, "text": GB.cfg()["notice"]["texts"].get(kind), **kw}


def _doc(targets=(), pages=(), kind="local", **kw):
    return {"research": {"targets": list(targets), "notice": _notice(kind, **kw)},
            **({"auto_refresh": {"pages": list(pages)}} if pages else {})}


class Texts(unittest.TestCase):
    """文と時間の目安は設定のファイル。時間の目安は今ある表の値(手元の情報で答える 約 1 分半)。"""

    def test_texts_in_config(self):
        N = GB.cfg()["notice"]
        self.assertEqual(N["texts"]["search"], SEARCH)
        self.assertEqual(N["texts"]["after_research"], AFTER)
        self.assertEqual(N["rebuilt_text"], "after_research")
        # 新しい数字を作らない: 調べた結果の文の目安は、手元の情報で答える文の目安と同じ
        tail = lambda t: re.search(r"[0-9 ]*分[半]?ほどかかります。$", t).group(0)
        self.assertEqual(tail(N["texts"]["after_research"]), tail(N["texts"]["local"]))

    def test_texts_not_in_code(self):
        src = (Path(GB.__file__)).read_text(encoding="utf-8")
        for t in (SEARCH, LOCAL, AFTER, "調べた結果をまとめて"):
            self.assertNotIn(t, src)

    def test_step_lines_follow_the_header_line(self):
        c = GB.cfg()
        for lines in (c["current_status"]["research"]["step_lines"], c["current_status"]["open"]["step_lines"]):
            text = " ".join(lines)
            self.assertNotIn("この資料では予告を出さない", text)
            self.assertIn("最初の検索の前に", text)
            self.assertIn("「読み直したページ」があるあいだは出さない", text)


class Cases(unittest.TestCase):
    """予告が出る場合と出ない場合(読み直しあり/調べるだけ/どちらも無し/調べて作り直したあと)。"""

    def test_refresh_holds_the_notice(self):
        for d in (_doc(pages=[PAGE]), _doc(targets=[TARGET], pages=[PAGE], kind="search")):
            self.assertIsNone(GB.notice_text(d))
            self.assertIn("- 予告: まだ出さない。", GB.notice_md_line(d)[0])
            self.assertTrue(GB.next_step_line(d).startswith("次にすること: 予告の前に: 読み直したページ 1 件を記録"))
            self.assertNotIn("分ほどかかります", GB.notice_md_line(d)[0] + GB.next_step_line(d))

    def test_research_only_gives_search_notice_before_search(self):
        d = _doc(targets=[TARGET], kind="search")
        self.assertEqual(GB.notice_text(d), SEARCH)
        line = GB.notice_md_line(d)[0]
        self.assertIn("- 予告(利用者への文。この質問で 1 回だけ):", line)
        self.assertIn(f"「{SEARCH}」", line)
        self.assertEqual(GB.next_step_line(d),
                         f"次にすること: 資料を最後まで読み、予告「{SEARCH}」の 1 行を出してから、節「調べる」を調べて記録し、資料を作り直す")

    def test_neither_gives_local_notice(self):
        d = _doc()
        self.assertEqual(GB.notice_text(d), LOCAL)
        self.assertEqual(GB.next_step_line(d), f"次にすること: 資料を最後まで読み、予告「{LOCAL}」の 1 行を出してから下書きを書く")

    def test_rebuilt_after_notice_says_given(self):
        d = _doc(kind="rebuilt", given=True)
        self.assertIsNone(GB.notice_text(d))
        self.assertEqual(GB.notice_md_line(d), [GB.cfg()["notice"]["given_line"]])
        self.assertEqual(GB.next_step_line(d), "次にすること: 予告はもう出している(新しい予告を出さない)。資料を最後まで読んで下書きを書く")
        d = _doc(targets=[TARGET], kind="rebuilt", given=True)      # 調べるが残っても、もう出した予告は出し直さない
        self.assertIsNone(GB.notice_text(d))
        self.assertNotIn("分ほどかかります", GB.notice_md_line(d)[0] + GB.next_step_line(d))
        self.assertIn("節「調べる」", GB.next_step_line(d))

    def test_rebuilt_without_notice_gives_after_research(self):
        d = _doc(kind="rebuilt", given=False)
        self.assertEqual(GB.notice_text(d), AFTER)
        self.assertIn(f"「{AFTER}」", GB.notice_md_line(d)[0])
        self.assertIn(f"予告「{AFTER}」", GB.next_step_line(d))
        d = _doc(targets=[TARGET], kind="rebuilt", given=False)     # まだ調べるが残るなら、検索の前に検索ありの文
        self.assertEqual(GB.notice_text(d), SEARCH)

    def test_rebuilt_with_refresh_still_holds(self):
        d = _doc(pages=[PAGE], kind="rebuilt", given=False)
        self.assertIsNone(GB.notice_text(d))
        self.assertIn("- 予告: まだ出さない。", GB.notice_md_line(d)[0])

    def test_cli_first_three_lines_unchanged(self):
        doc = dict(_doc(targets=[TARGET], kind="search"), id="b-x")
        out = io.StringIO()
        with mock.patch.object(GB, "build_refreshed", lambda q, **kw: doc), mock.patch.object(GB, "save", lambda d: ("j.json", "m.md")), \
                redirect_stdout(out):
            self.assertEqual(ask.main(["brief", Q, "--now", NOW.isoformat(), "--no-refresh"]), 0)
        lines = out.getvalue().strip().splitlines()
        self.assertEqual(lines[:3], ["b-x", "j.json", "m.md"])
        self.assertIn(f"予告「{SEARCH}」", lines[3])


class GivenInThisFlow(unittest.TestCase):
    """調べる → 作り直し: 予告をもう出したかは、同じ質問の前の資料(open_once_hours の中)で決める。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ikimono-notice-after-research-")
        self.env = mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def save(self, bid, minutes, doc, question=Q):
        d = GB.brief_dir()
        d.mkdir(parents=True, exist_ok=True)
        doc = dict(doc, id=bid, question=question, now=(NOW + timedelta(minutes=minutes)).isoformat())
        (d / f"{bid}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        return doc

    def rebuilt(self, minutes=5, bid="b20261203-0000000f"):
        n = GB._with_given(_notice("rebuilt"), Q, NOW + timedelta(minutes=minutes), None, GB.cfg(), bid)
        return {"id": bid, "research": {"targets": [], "notice": n}}

    def test_search_then_rebuilt_once(self):
        self.save("b20261203-00000001", 0, _doc(targets=[TARGET], kind="search"))
        d = self.rebuilt()
        self.assertTrue(d["research"]["notice"]["given"])
        self.assertIsNone(GB.notice_text(d))

    def test_refresh_and_research_then_rebuilt_gives_after_research(self):
        self.save("b20261203-00000001", 0, _doc(targets=[TARGET], pages=[PAGE], kind="search"))
        d = self.rebuilt()
        self.assertFalse(d["research"]["notice"]["given"])
        self.assertEqual(GB.notice_text(d), AFTER)

    def test_three_briefs_chain(self):
        # 読み直しあり → 記録して作り直し(調べるだけ・予告) → 調べて作り直し(予告済み) → もう一度作り直し(予告済み)
        self.save("b20261203-00000001", 0, _doc(targets=[TARGET], pages=[PAGE], kind="search"))
        self.save("b20261203-00000002", 2, _doc(targets=[TARGET], kind="search"))
        b3 = self.save("b20261203-00000003", 6, self.rebuilt(6, "b20261203-00000003"))
        self.assertTrue(b3["research"]["notice"]["given"])
        b4 = self.rebuilt(9, "b20261203-00000004")
        self.assertTrue(b4["research"]["notice"]["given"])

    def test_outside_window_or_other_question_not_counted(self):
        win = CS.open_once_hours() * 60
        self.save("b20261203-00000001", -(win + 1), _doc(targets=[TARGET], kind="search"))
        self.save("b20261203-00000002", 0, _doc(targets=[TARGET], kind="search"), question="別の質問(作り物)")
        self.assertFalse(self.rebuilt()["research"]["notice"]["given"])

    def test_same_id_not_counted(self):
        # --now を固定して同じ資料を作り直したとき(同じ id で上書き)は、自分を「前の資料」に数えない
        self.save("b20261203-0000000f", 5, _doc(kind="rebuilt", given=False))
        self.assertFalse(self.rebuilt()["research"]["notice"]["given"])

    def test_reasked_local_question_gets_its_notice(self):
        # 調べていない同じ質問を 30 分の中にもう一度聞いた: 作り直しではないので、予告はその質問で 1 回出す
        self.save("b20261203-00000001", 0, _doc())
        n = GB.answer_notice(Q, [], NOW + timedelta(minutes=10))
        self.assertEqual(n["kind"], "local")
        n = GB._with_given(n, Q, NOW + timedelta(minutes=10), None, GB.cfg(), "b20261203-00000002")
        self.assertNotIn("given", n)
        self.assertEqual(GB.notice_text({"research": {"targets": [], "notice": n}}), LOCAL)


if __name__ == "__main__":
    unittest.main()
