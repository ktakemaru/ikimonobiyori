"""読めなかった情報源の決まった文(2026-12-07 夜の自動運転 第7部 7-2。決定 7)。合成データ(通信しない)。
ask research unread で残すと、資料の unread_sources に決まった文が入り、答えにその文が無ければ照合が止める(unread_sources_missing)。"""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import ask
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_verify as GV
from ikimonobiyori import research as RS

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=JST)
Q = "今週末、ハクチョウが見られる場所は?(作り物)"


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ikimono-unread-")
        self.env = mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def save(self, bid, question=Q, minutes=0):
        d = GB.brief_dir()
        d.mkdir(parents=True, exist_ok=True)
        doc = {"id": bid, "question": question, "now": (NOW + timedelta(minutes=minutes)).isoformat()}
        (d / f"{bid}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        return doc


class Line(unittest.TestCase):
    def test_line_has_count_and_targets(self):
        line = RS.unread_line([{"target": "試験の沼"}, {"target": "試験の池"}, {"target": "試験の沼"}])
        self.assertEqual(line, "2件は読めなかったため、確かめられていません(対象: 試験の沼・試験の池)。")
        self.assertIsNone(RS.unread_line([]))

    def test_text_in_config(self):
        R = GB.cfg()["research"]["unread"]
        self.assertIn("{n}件は読めなかったため", R["line"])
        self.assertIn("{line}", R["brief_line"])


class Record(Env):
    def test_note_and_read_back_by_brief(self):
        r = RS.note_unread("b1", "試験の沼", url="https://example.jp/x", reason="403", now=NOW)
        self.assertEqual(len(r["unread"]), 1)
        RS.note_unread("b1", "試験の沼", now=NOW)                # 同じ対象は 1 件
        got = RS.unread_for(Q, "b1", NOW)
        self.assertEqual([x["target"] for x in got["items"]], ["試験の沼"])
        self.assertEqual(got["line"], "1件は読めなかったため、確かめられていません(対象: 試験の沼)。")

    def test_rebuilt_brief_of_the_same_question_gets_it(self):
        self.save("b1")
        RS.note_unread("b1", "試験の沼", now=NOW)
        self.assertIsNotNone(RS.unread_for(Q, "b2", NOW + timedelta(minutes=10)))
        self.assertIsNone(RS.unread_for("別の質問", "b2", NOW + timedelta(minutes=10)))
        self.assertIsNone(RS.unread_for(Q, "b2", NOW + timedelta(hours=RS.cfg()["once_hours"] + 1)))

    def test_nothing_recorded_is_none(self):
        self.assertIsNone(RS.unread_for(Q, "b1", NOW))
        with self.assertRaises(ValueError):
            RS.note_unread("b1", " ", now=NOW)

    def test_cli_writes_the_line_into_the_brief(self):
        self.save("b1")
        saved = []
        with redirect_stdout(io.StringIO()), mock.patch.object(GB, "save", lambda d: saved.append(d) or ("j", "m")):
            rc = ask.main(["research", "unread", "--brief", "b1", "--place", "試験の沼", "https://example.jp/x", "--reason", "403",
                           "--now", NOW.isoformat()])
        self.assertEqual(rc, 0)
        self.assertEqual(saved[0]["unread_sources"]["line"], "1件は読めなかったため、確かめられていません(対象: 試験の沼)。")
        self.assertEqual(saved[0]["unread_sources"]["items"][0]["url"], "https://example.jp/x")

    def test_rebuilt_brief_has_the_line_in_json_and_md(self):
        doc = GB.build(Q, now=NOW)
        self.assertNotIn("unread_sources", doc)
        GB.save(doc)                                            # ask brief と同じく、資料を置いてから記録する
        RS.note_unread(doc["id"], "試験の沼", now=NOW)
        doc2 = GB.build(Q, now=NOW + timedelta(minutes=5))
        self.assertEqual(doc2["unread_sources"]["line"], "1件は読めなかったため、確かめられていません(対象: 試験の沼)。")
        self.assertIn(doc2["unread_sources"]["line"], GB.render_md(doc2))


class Verify(unittest.TestCase):
    LINE = "1件は読めなかったため、確かめられていません(対象: 試験の沼)。"

    def brief(self):
        return {"unread_sources": {"items": [{"target": "試験の沼"}], "line": self.LINE}}

    def test_missing_line_stops(self):
        errs = GV.unread_errors("## 注意\n- 天気が変わりやすい。\n", self.brief(), GB.cfg())
        self.assertEqual([e["code"] for e in errs], ["unread_sources_missing"])

    def test_line_present_passes(self):
        self.assertEqual(GV.unread_errors(f"## 注意\n- {self.LINE}\n", self.brief(), GB.cfg()), [])
        self.assertEqual(GV.unread_errors(f"## 注意\n- **1件は読めなかったため**、確かめられていません(対象: 試験の沼)。\n", self.brief(), GB.cfg()), [])

    def test_no_unread_no_check(self):
        self.assertEqual(GV.unread_errors("本文", {}, GB.cfg()), [])


if __name__ == "__main__":
    unittest.main()
