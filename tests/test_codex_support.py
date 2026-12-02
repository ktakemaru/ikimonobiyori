"""2026-12-03 指示書 day-20261203 第1部: Codex の 2 本を今の main に取り込んだあとの同等の確かめ。通信しない(Codex の実物は起動しない)。

12/2 のあと main で足した検査(読み直しを記録しないまま作り直した資料で答えたら照合で止める `refresh_not_recorded_before_rebuild`、
読み直し・調べるを済ませてから予告する手順)が、Codex のフックの入口からも Claude Code と同じに効くかを確かめる。
- 照合の側(`ask verify`): 検査はデータ置き場の資料と記録だけで決まるので、どの環境でも同じ(フックの無い環境でも効く)。
- フックの側: 照合に通らなかった文は「合格した文」にならないので、Claude Code と Codex の (イ)(ア) が同じく止める。"""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)
import test_codex_hook as TC

from ikimonobiyori import codex_hook as CH
from ikimonobiyori import current_status as CS
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_verify as GV
from ikimonobiyori import stop_hook as SH

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 3, 10, 0, tzinfo=JST)
Q = "今週末、ハクチョウが見られる場所は?(作り物)"
URL = "https://example.jp/test-swan/current"
PAGE = {"url": URL, "name": "試験の白鳥の沼", "subject": "birds", "result": "changed", "publisher": "試験の町", "text_path": "x.txt"}

BRIEF = TC.ask("brief", Q)
BRIEF2 = TC.ask("brief", Q)
RECORD = TC.ask("record", "--batch", "reads.json")
SEARCHED = TC.ask("research", "searched", "--brief", "b1", "--place", "試験の白鳥の沼", "--none")
VERIFY = TC.ask("verify", "d.txt", "--brief", "b2")
DRAFT = "試験の白鳥の沼で見られます。"

# (名前, 手順, 最後の文, 期待: 止めるか, 判定の語)。main の新しい手順(読み直しを記録 → 作り直す → 照合)の形
CASES = [
    ("読み直しを記録して作り直し、合格した文を送る", [BRIEF, RECORD, BRIEF2, VERIFY], TC.GOOD, False, "guide_checked"),
    ("記録する事実が無かった印を残して作り直し、合格した文を送る", [BRIEF, SEARCHED, BRIEF2, VERIFY], TC.GOOD, False, "guide_checked"),
    # 照合が refresh_not_recorded_before_rebuild で不合格 → 合格した文が無い → 下書きを送ろうとすると止まる
    ("記録しないまま作り直し、照合に通らない下書きを送る", [BRIEF, BRIEF2, VERIFY], DRAFT, True, "guide_mismatch"),
    ("作り直した資料で照合をせずに送る", [BRIEF, RECORD, BRIEF2], DRAFT, True, "guide_no_verify"),
    ("作り直す前の照合だけで送る", [BRIEF, VERIFY, RECORD, BRIEF2], TC.GOOD, True, "guide_no_verify"),
]


class HookParityWithMainChecks(unittest.TestCase):
    # test_codex_hook.Parity の作りを借りる(継ぐと、あちらのテストがここでも走るため)
    setUp, tearDown, env, three = TC.Parity.setUp, TC.Parity.tearDown, TC.Parity.env, TC.Parity.three

    def test_main_flow_cases_decide_the_same(self):
        for i, (name, steps, msg, block, why) in enumerate(CASES):
            with self.subTest(name):
                claude, rec, tr = self.three(100 + i, Q, steps, msg)
                self.assertEqual((claude["block"], claude["why"]), (block, why), "Claude Code の判定(前提)")
                self.assertEqual((rec["block"], rec["why"], rec["reasons"]), (claude["block"], claude["why"], claude["reasons"]), "Codex (イ)")
                self.assertEqual((tr["block"], tr["why"], tr["reasons"]), (claude["block"], claude["why"], claude["reasons"]), "Codex (ア)")


class VerifySideIsTheSame(unittest.TestCase):
    """照合の検査はデータ置き場だけで決まる: Codex のフックの記録(利用者の文・呼び出しの記録)があってもなくても同じ結果。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ikimono-codex-support-")
        self.envp = mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": self.tmp.name})
        self.envp.start()
        d = GB.brief_dir()
        d.mkdir(parents=True, exist_ok=True)
        self.prev = {"id": "b20261203-00000001", "question": Q, "now": NOW.isoformat(), "facts": [], "auto_refresh": {"pages": [PAGE]}}
        self.cur = {"id": "b20261203-00000002", "question": Q, "now": (NOW + timedelta(minutes=5)).isoformat(),
                    "facts": [], "current_status": {"places": []}}
        for doc in (self.prev, self.cur):
            (d / f"{doc['id']}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.envp.stop()
        self.tmp.cleanup()

    def codes(self):
        return [x["code"] for x in CS.current_status_errors([], "", self.cur, GB.cfg(), None, GV._err)]

    def test_codex_records_do_not_change_the_verify_result(self):
        before = self.codes()
        self.assertIn("refresh_not_recorded_before_rebuild", before)
        env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}
        TC.CodexRecords(env).write(Q, [BRIEF, BRIEF2, VERIFY])       # Codex のフックと ask の入口が残す記録
        self.assertTrue((CH._prompt_path(env)).exists())
        self.assertEqual(self.codes(), before)

    def test_hook_blocks_the_failed_draft_in_both(self):
        """照合に通らなかった下書き(合格した文の記録が無い)を、Claude Code の判定と Codex の入口が同じく止める。"""
        env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}
        TC.CodexRecords(env).write(Q, [BRIEF, BRIEF2, VERIFY])
        payload = {"session_id": "s1", "turn_id": "turn-2", "transcript_path": None, "last_assistant_message": DRAFT}
        out = CH.run(payload, env=env, now=NOW)
        self.assertEqual(out["decision"], "block")
        claude = SH.decide(payload, SH.read_turn(TC.claude_lines(Q, [BRIEF, BRIEF2, VERIFY])), None,
                           guide_ok=lambda m: GV.accepts(m, NOW, env))
        self.assertEqual((claude["block"], claude["why"]), (True, "guide_mismatch"))
        self.assertIn(claude["reasons"][0], out["reason"])


if __name__ == "__main__":
    unittest.main()
