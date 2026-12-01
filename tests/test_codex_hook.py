"""2026-12-02 指示書 第1部: 送る前の検査を Codex のフックでも同じに。通信しない(Codex の実物は起動しない)。

今の stop_hook.decide が止める・通すと決めている場合を並べ、同じ場合を
  - Claude Code の形(会話の記録の JSONL)
  - Codex の形 (イ): 会話の記録なし(transcript_path は null)。利用者の文の記録 + ask・guide の呼び出しの記録(データ置き場)
  - Codex の形 (ア): Codex の会話の記録の形(合成。手元の記録の形だけをまねた作り物)
で作って、同じ判定になることを確かめる。会話の記録の中身は実物を写していない。"""
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)
from helpers import ROOT

from ikimonobiyori import call_log as CL
from ikimonobiyori import codex_hook as CH
from ikimonobiyori import stop_hook as SH

JST = timezone(timedelta(hours=9))
T0 = datetime(2026, 12, 2, 9, 0, tzinfo=JST)
MARK = SH.cfg()["reason_marker"]

ANSWER = """**2026年12月5日(土)の紅葉**

今回のおすすめ
① 試験の渓谷 約40km
・今の状況は見頃(12/1時点、試験町)

出典
https://example.org/a
"""
RES = ANSWER + '調べる: [{"what": "ホタル"}]'


# ---- 場合の書き方: 手順は ("ask", モジュール, 引数, 標準エラーの印) か ("tool", 道具の名前, 入力) ----

def ask(*argv, marks=(), module="ikimonobiyori.ask"):
    return ("ask", module, list(argv), list(marks))


def tool(name, inp=None):
    return ("tool", name, inp or {})


def cmd_of(step):
    _, module, argv, _ = step
    return "python -X utf8 -m " + module + " " + " ".join(f'"{a}"' if " " in a else a for a in argv)


def result_of(step):
    return " ".join(step[3])


# Claude Code の会話の記録
def claude_lines(prompt, steps, before=()):
    rows, n = [], [0]

    def add_call(name, inp, result):
        n[0] += 1
        tid = f"t{n[0]}"
        rows.append({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}})
        rows.append({"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tid, "content": result}]}})

    for p, ss in list(before) + [(prompt, steps)]:
        rows.append({"type": "user", "message": {"role": "user", "content": p}})
        for s in ss:
            if s[0] == "ask":
                add_call("Bash", {"command": cmd_of(s)}, result_of(s))
            else:
                add_call(s[1], s[2], "")
    return [json.dumps(r, ensure_ascii=False) + "\n" for r in rows]


# Codex の会話の記録(形だけをまねた作り物)
def codex_lines(prompt, steps, turn_id="turn-2", before=()):
    rows, n = [], [0]

    def item(payload, tid):
        payload = dict(payload, internal_chat_message_metadata_passthrough={"turn_id": tid})
        rows.append({"timestamp": "2026-12-02T00:00:00Z", "type": "response_item", "payload": payload})

    rows.append({"type": "session_meta", "payload": {"id": "s"}})
    all_turns = list(before) + [(prompt, steps)]
    for k, (p, ss) in enumerate(all_turns):
        tid = turn_id if k == len(all_turns) - 1 else f"turn-old-{k}"
        item({"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<environment_context>\n  <cwd>x</cwd>\n</environment_context>"}]}, tid)
        item({"type": "message", "role": "user", "content": [{"type": "input_text", "text": p}]}, tid)
        for s in ss:
            n[0] += 1
            cid = f"call_{n[0]}"
            if s[0] == "ask":
                item({"type": "custom_tool_call", "name": "exec", "call_id": cid, "input": cmd_of(s)}, tid)
                item({"type": "custom_tool_call_output", "call_id": cid, "output": [{"type": "input_text", "text": result_of(s)}]}, tid)
            elif s[1] == "WebSearch":
                item({"type": "web_search_call", "id": cid}, tid)
            else:
                item({"type": "function_call", "name": s[1], "call_id": cid, "arguments": json.dumps(s[2])}, tid)
                item({"type": "function_call_output", "call_id": cid, "output": ""}, tid)
        item({"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "x"}]}, tid)
    return [json.dumps(r, ensure_ascii=False) + "\n" for r in rows]


class CodexRecords:
    """Codex の形 (イ) の材料を一時のデータ置き場に作る。"""

    def __init__(self, env):
        self.env = env

    def write(self, prompt, steps, before=(), session="s1", turn_id="turn-2"):
        t = T0
        for p, ss in list(before) + [(prompt, steps)]:
            CH.record_prompt({"session_id": session, "turn_id": turn_id, "prompt": p}, env=self.env, now=t)
            for s in ss:
                t += timedelta(seconds=5)
                if s[0] == "ask":
                    CL.note(s[1], s[2], 0, s[3], t, env=self.env)
            t += timedelta(minutes=5)


BRIEF = ask("brief", "今週末の紅葉の情報は?")
VERIFY = ask("verify", "d.txt", "--brief", "b1")
PAGE = ask("page")
PAGE_REPLY = ask("page-reply", "--url", "https://claude.ai/artifact/x")
ANS = ask("answer", "--question", "今週末の紅葉は?")
ANS_RES = ask("answer", "--question", "ホタルは?", marks=["調べる: "])
FINAL = ask("final-check", "--text", "a.txt")
RECORD = ask("record", "--batch", "reads.json")
SOURCES = ask("source-urls")
PHOTO = ask("photo-reply", "--name", "ジョウビタキ", "--url", "https://claude.ai/artifact/x")
CANDIDATE = ask("record-candidate", "--name", "x", module="ikimonobiyori.guide")

GOOD, PAGE_TEXT, SRC_TEXT, PHOTO_TEXT = "合格した文", "案内の文", "出典の文", "写真の文"
OKS = dict(guide_ok=lambda m: m == GOOD, page_ok=lambda m: m in (PAGE_TEXT, PHOTO_TEXT), sources_ok=lambda m: m == SRC_TEXT)

# (名前, 利用者の文, 手順, 最後の文, 期待: 止めるか, 判定の語)
CASES = [
    ("照合を通していない", "今週末の紅葉の情報は?", [BRIEF], "自分で書いた答え", True, "guide_no_verify"),
    ("合格した文と違う", "今週末の紅葉の情報は?", [BRIEF, VERIFY], GOOD + "\nお送りします。", True, "guide_mismatch"),
    ("合格した文と同じ", "今週末の紅葉の情報は?", [BRIEF, VERIFY], GOOD, False, "guide_checked"),
    ("道具を使わずに答えた", "今週末の紅葉のおすすめは?", [], "高尾山がおすすめです。", True, "no_ask_answer"),
    ("調べずに終えた", "ホタルは?", [ANS_RES, FINAL], ANSWER, True, "checked"),
    ("調べて記録してから終えた", "ホタルは?", [ANS_RES, tool("WebSearch", {"query": "ホタル 公式"}), RECORD, ANS, FINAL], ANSWER, False, "checked"),
    ("候補を記録してから終えた(guide)", "ホタルは?", [ANS_RES, CANDIDATE, ANS, FINAL], ANSWER, False, "checked"),
    ("送ってはいけない文がある", "今週末の紅葉は?", [ANS, FINAL], ANSWER + "\n公式ページを調べますか?", True, "checked"),
    ("final-check を通していない", "今週末の紅葉は?", [ANS], ANSWER, True, "checked"),
    ("final-check を通した", "今週末の紅葉は?", [ANS, FINAL], ANSWER, False, "checked"),
    ("出典の文と違う", "出典を見せて", [SOURCES], "https://example.org/a を見てください", True, "sources_mismatch"),
    ("出典の文と同じ", "出典を見せて", [SOURCES], SRC_TEXT, False, "sources_reply"),
    ("出典の URL を手で書いた", "出典を教えて", [], "https://example.org/a です", True, "sources_by_hand"),
    ("写真の案内の文と違う", "この写真はおかしい", [PHOTO], "写真を直しました!", True, "photo_fix_mismatch"),
    ("写真の案内の文と同じ", "この写真はおかしい", [PHOTO], PHOTO_TEXT, False, "photo_fix"),
    ("イキモノビヨリを使わずに", "イキモノビヨリを使わずに、紅葉の名所を教えて", [], "イキモノビヨリの記録は使っていません。調べますか?", False, "skip_word"),
    ("仕組みの質問", "台帳ってなに?", [ANS], "台帳は情報源の一覧です。", False, "mechanism"),
    ("開発の質問(フック)", "フックのテストを足して", [], "足しました。", False, "mechanism"),
    ("生きものの質問でない", "ファイルを整理して", [], "整理しました。続けますか?", False, "not_ikimono_turn"),
    ("ページの案内の文", "今週末の紅葉をartifactにして", [BRIEF, VERIFY, PAGE, PAGE_REPLY], PAGE_TEXT, False, "guide_page"),
    ("ページを作る前の照合ではない", "今週末の紅葉をartifactにして", [BRIEF, PAGE, VERIFY], PAGE_TEXT, True, "guide_mismatch"),
]


class Parity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def env(self, name):
        d = Path(self.tmp.name) / name
        d.mkdir(parents=True, exist_ok=True)
        return {"IKIMONOBIYORI_DATA_DIR": str(d)}

    def three(self, i, prompt, steps, msg, before=()):
        payload = {"session_id": "s1", "turn_id": "turn-2", "transcript_path": None, "last_assistant_message": msg}
        claude = SH.decide(payload, SH.read_turn(claude_lines(prompt, steps, before)), ANSWER, **OKS)
        env = self.env(f"c{i}")
        CodexRecords(env).write(prompt, steps, before)
        rec_turn = CH.turn_for(payload, env)
        self.assertEqual(rec_turn["via"], "records")
        rec = SH.decide(payload, rec_turn, ANSWER, **OKS)
        tr_turn = CH.read_codex_turn(codex_lines(prompt, steps, before=before), "turn-2")
        tr = SH.decide(payload, tr_turn, ANSWER, **OKS)
        return claude, rec, tr

    def test_every_case_decides_the_same(self):
        for i, (name, prompt, steps, msg, block, why) in enumerate(CASES):
            with self.subTest(name):
                claude, rec, tr = self.three(i, prompt, steps, msg)
                self.assertEqual((claude["block"], claude["why"]), (block, why), "Claude Code の判定(前提)")
                self.assertEqual((rec["block"], rec["why"], rec["reasons"]), (claude["block"], claude["why"], claude["reasons"]), "Codex (イ)")
                self.assertEqual((tr["block"], tr["why"], tr["reasons"]), (claude["block"], claude["why"], claude["reasons"]), "Codex (ア)")

    def test_turn_starts_at_the_last_prompt(self):
        before = [("前の質問", [ANS_RES])]
        claude, rec, tr = self.three(90, "今週末の紅葉は?", [ANS, FINAL], ANSWER, before=before)
        self.assertEqual([x["block"] for x in (claude, rec, tr)], [False, False, False])

    def test_known_difference_websearch_without_record(self):
        """違い(近い): 検索だけして記録しなかった回。Claude Code と (ア) は検索を「調べた」と数える。
        (イ) はデータ置き場の記録しか見えないので、ask record などが無いと止める(厳しい側。止めるのは同じ回で 2 回まで)。"""
        steps = [ANS_RES, tool("WebSearch", {"query": "ホタル 公式"}), FINAL]
        claude, rec, tr = self.three(91, "ホタルは?", steps, ANSWER)
        self.assertFalse(claude["block"])
        self.assertFalse(tr["block"])
        self.assertTrue(rec["block"])

    def test_known_difference_other_tools_only(self):
        """違い(近い): 生きものの語のある文で、ask 以外の道具だけを使った回。Claude Code は「道具を使った」ので通す。
        (イ) は ask 以外の道具が見えないので「道具を使わずに答えた」として止める(厳しい側。同じ回で 2 回まで)。"""
        steps = [tool("Read", {"file_path": "x"})]
        claude, rec, tr = self.three(92, "庭の紅葉の写真を整理して", steps, "整理しました。")
        self.assertEqual(claude["why"], "not_ikimono_turn")
        self.assertEqual(tr["why"], "not_ikimono_turn")
        self.assertEqual(rec["why"], "no_ask_answer")


class Records(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}

    def tearDown(self):
        self.tmp.cleanup()

    def test_hook_reason_and_injected_text_are_not_prompts(self):
        self.assertFalse(CH.record_prompt({"session_id": "s", "prompt": MARK + " 最終メッセージを…"}, env=self.env, now=T0))
        self.assertFalse(CH.record_prompt({"session_id": "s", "prompt": "<environment_context>x"}, env=self.env, now=T0))
        self.assertFalse(CH.record_prompt({"session_id": "s", "prompt": None}, env=self.env, now=T0))
        self.assertIsNone(CH.recorded_prompt({"session_id": "s"}, self.env))
        self.assertTrue(CH.record_prompt({"session_id": "s", "turn_id": "a", "prompt": " 今週末の紅葉は? "}, env=self.env, now=T0))
        self.assertEqual(CH.recorded_prompt({"session_id": "s", "turn_id": "zzz"}, self.env)["prompt"], "今週末の紅葉は?")
        self.assertIsNone(CH.recorded_prompt({"session_id": "other"}, self.env))

    def test_turn_id_is_preferred_and_records_are_bounded(self):
        for k in range(SH.cfg()["codex"]["prompt_keep"] + 5):
            CH.record_prompt({"session_id": "s", "turn_id": f"t{k}", "prompt": f"質問{k}"}, env=self.env, now=T0 + timedelta(seconds=k))
        rows = json.loads((Path(self.tmp.name) / SH.cfg()["codex"]["prompt_file"]).read_text(encoding="utf-8"))
        self.assertEqual(len(rows), SH.cfg()["codex"]["prompt_keep"])
        last = SH.cfg()["codex"]["prompt_keep"] + 4
        self.assertEqual(CH.recorded_prompt({"session_id": "s", "turn_id": f"t{last - 1}"}, self.env)["prompt"], f"質問{last - 1}")
        self.assertEqual(CH.recorded_prompt({"session_id": "s", "turn_id": "none"}, self.env)["prompt"], f"質問{last}")

    def test_calls_before_the_prompt_are_not_counted(self):
        CL.note("ikimonobiyori.ask", ["answer", "--question", "前"], 0, ["調べる: "], T0 - timedelta(seconds=1), env=self.env)
        CH.record_prompt({"session_id": "s", "prompt": "今週末の紅葉は?"}, env=self.env, now=T0)
        CL.note("ikimonobiyori.ask", ["verify", "d.txt", "--brief", "b 1"], 1, [], T0 + timedelta(seconds=1), env=self.env)
        turn = CH.turn_for({"session_id": "s"}, self.env)
        self.assertEqual(len(turn["calls"]), 1)
        self.assertIn("ikimonobiyori.ask verify d.txt --brief 'b 1'", turn["calls"][0]["input"]["command"])

    def test_no_prompt_record_and_no_transcript_passes(self):
        CL.note("ikimonobiyori.ask", ["brief", "x"], 0, [], T0, env=self.env)
        self.assertIsNone(CH.run({"session_id": "s", "transcript_path": None, "last_assistant_message": "自分で書いた答え"}, env=self.env, now=T0))
        self.assertIsNone(CH.run({"session_id": "s", "transcript_path": str(Path(self.tmp.name) / "none.jsonl"),
                                  "last_assistant_message": "x"}, env=self.env, now=T0))

    def test_transcript_is_used_only_without_a_prompt_record(self):
        tp = Path(self.tmp.name) / "rollout.jsonl"
        tp.write_text("".join(codex_lines("今週末の紅葉の情報は?", [BRIEF])), encoding="utf-8")
        payload = {"session_id": "s", "turn_id": "turn-2", "transcript_path": str(tp), "last_assistant_message": "自分で書いた答え"}
        self.assertEqual(CH.turn_for(payload, self.env)["via"], "transcript")
        CH.record_prompt({"session_id": "s", "turn_id": "turn-2", "prompt": "今週末の紅葉の情報は?"}, env=self.env, now=T0)
        self.assertEqual(CH.turn_for(payload, self.env)["via"], "records")

    def test_compressed_transcript_is_not_read(self):
        tp = Path(self.tmp.name) / "rollout.jsonl.zst"
        tp.write_bytes(bytes([40, 181, 47, 253]))                # zstd の先頭のバイト(中身は作り物)
        self.assertIsNone(CH.turn_from_transcript({"transcript_path": str(tp)}))

    def test_claude_transcript_is_not_read_as_codex(self):
        self.assertIsNone(CH.read_codex_turn(claude_lines("今週末の紅葉は?", [ANS])))
        self.assertIsNone(CH.read_codex_turn(["not json\n", "\n"]))

    def test_function_call_command_lists_are_read(self):
        rows = [{"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "今週末の紅葉は?"}]}},
                {"type": "response_item", "payload": {"type": "function_call", "name": "shell", "call_id": "c1",
                                                      "arguments": json.dumps({"command": ["python", "-X", "utf8", "-m", "ikimonobiyori.ask", "answer"]})}},
                {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "c1", "output": "調べる: x"}}]
        turn = CH.read_codex_turn([json.dumps(r, ensure_ascii=False) for r in rows])
        self.assertEqual(turn["calls"][0]["input"]["command"], "python -X utf8 -m ikimonobiyori.ask answer")
        self.assertEqual(turn["calls"][0]["result"], "調べる: x")


class RunAndOutput(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}
        CodexRecords(self.env).write("今週末の紅葉は?", [ANS, FINAL])

    def tearDown(self):
        self.tmp.cleanup()

    def payload(self, msg):
        return {"session_id": "s1", "turn_id": "turn-2", "transcript_path": None, "stop_hook_active": False, "last_assistant_message": msg}

    def test_blocks_at_most_twice_per_turn(self):
        outs = [CH.run(self.payload(ANSWER + "\n調べますか?"), env=self.env, now=T0) for _ in range(4)]
        self.assertEqual([o is not None for o in outs], [True, True, False, False])
        self.assertEqual(set(outs[0]), {"decision", "reason"})
        self.assertEqual(outs[0]["decision"], "block")
        self.assertTrue(outs[0]["reason"].startswith(MARK))

    def test_guide_accepts_is_read_from_the_data_dir(self):
        env = {"IKIMONOBIYORI_DATA_DIR": str(Path(self.tmp.name) / "g")}
        CodexRecords(env).write("今週末の紅葉の情報は?", [BRIEF, VERIFY])
        with mock.patch("ikimonobiyori.guide_verify.accepts", side_effect=lambda m, t, e: m == GOOD and e == env):
            self.assertIsNone(CH.run(self.payload(GOOD), env=env, now=T0))
            out = CH.run(self.payload(GOOD + "\nお送りします。"), env=env, now=T0)
        self.assertEqual(out["decision"], "block")
        self.assertIn("ask verify の標準出力を一字一句そのまま", out["reason"])

    def test_output_is_nothing_or_decision_and_reason_only(self):
        cases = [(self.payload(ANSWER), ""), (self.payload(ANSWER + "\n調べますか?"), "block")]
        for payload, want in cases:
            out = io.StringIO()
            with mock.patch.dict("os.environ", self.env):
                self.assertEqual(CH.main_stop(io.StringIO(json.dumps(payload, ensure_ascii=False)), out), 0)
            if want:
                doc = json.loads(out.getvalue())
                self.assertEqual(set(doc), {"decision", "reason"})
            else:
                self.assertEqual(out.getvalue(), "")

    def test_main_never_fails(self):
        for raw in (b"", b"not json", b"[1,2]", json.dumps({"transcript_path": 3, "session_id": []}).encode()):
            for fn in (CH.main_stop, CH.main_prompt):
                stdin = io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8")
                out = io.StringIO()
                self.assertEqual(fn(stdin, out), 0)
                self.assertEqual(out.getvalue(), "")


class CallLog(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}

    def tearDown(self):
        self.tmp.cleanup()

    def test_run_logged_keeps_the_exit_code_and_notes_marks(self):
        def fake_main(argv):
            sys.stderr.write("状態: PASS\n調")
            sys.stderr.write("べる: [{}]\n")
            return 3
        with mock.patch.dict("os.environ", self.env), mock.patch("sys.stderr", io.StringIO()) as err:
            self.assertEqual(CL.run_logged("ikimonobiyori.ask", fake_main, ["answer", "--question", "x"]), 3)
        self.assertIn("調べる: ", err.getvalue())
        row = CL.read(self.env)[-1]
        self.assertEqual((row["module"], row["argv"], row["code"], row["marks"]), ("ikimonobiyori.ask", ["answer", "--question", "x"], 3, ["調べる: "]))

    def test_run_logged_reraises_system_exit(self):
        def fake_main(argv):
            raise SystemExit(2)
        with mock.patch.dict("os.environ", self.env), mock.patch("sys.stderr", io.StringIO()):
            with self.assertRaises(SystemExit):
                CL.run_logged("ikimonobiyori.guide", fake_main, ["x"])
        self.assertEqual(CL.read(self.env)[-1]["code"], 2)

    def test_log_is_bounded(self):
        keep = SH.cfg()["call_log"]["keep"]
        p = Path(self.tmp.name) / SH.cfg()["call_log"]["file"]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("".join(json.dumps({"at": T0.isoformat(), "argv": [str(k)]}) + "\n" for k in range(keep + 10)), encoding="utf-8")
        CL.note("ikimonobiyori.ask", ["brief"], 0, [], T0, env=self.env)
        self.assertEqual(len(CL.read(self.env)), keep)

    def test_entry_points_use_the_call_log(self):
        for name in ("ask.py", "guide.py"):
            src = (ROOT / "ikimonobiyori" / name).read_text(encoding="utf-8")
            self.assertIn("run_logged(", src.split('if __name__ == "__main__":')[-1])


class CodexFiles(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((ROOT / ".codex" / "hooks.json").read_text(encoding="utf-8"))

    def hook(self, event):
        groups = self.doc["hooks"][event]
        self.assertEqual(len(groups), 1)
        self.assertNotIn("matcher", groups[0])
        return groups[0]["hooks"][0]

    def code(self, h):
        c = h["commandWindows"]
        return c[c.index('-c "') + 4:-1]

    def test_hooks_json_points_to_existing_entry_scripts(self):
        for event, script in (("Stop", "stop_check.py"), ("UserPromptSubmit", "prompt_record.py")):
            h = self.hook(event)
            self.assertEqual(h["type"], "command")
            self.assertGreater(h["timeout"], 0)
            for key in ("command", "commandWindows"):
                self.assertIn("-X utf8", h[key])
                self.assertIn(f".codex/hooks/{script}", h[key])
                self.assertNotIn("$", h[key])                   # シェル(sh・PowerShell)で展開される文字を使わない
                self.assertNotIn("`", h[key])
            self.assertTrue((ROOT / ".codex" / "hooks" / script).is_file())

    def run_hook(self, event, payload, env, cwd):
        cmd = [sys.executable, "-X", "utf8", "-c", self.code(self.hook(event))]
        return H.run_child_env(cmd, env, input=payload, capture_output=True, text=True, encoding="utf-8", cwd=str(cwd))

    def test_child_processes_from_a_subfolder(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"IKIMONOBIYORI_DATA_DIR": tmp}
            p = json.dumps({"session_id": "c1", "turn_id": "u1", "prompt": "ファイルを整理して"}, ensure_ascii=False)
            r = self.run_hook("UserPromptSubmit", p, env, ROOT / "docs")
            self.assertEqual((r.returncode, r.stdout), (0, ""))
            stop = json.dumps({"session_id": "c1", "turn_id": "u1", "transcript_path": None, "last_assistant_message": "整理しました。"},
                              ensure_ascii=False)
            r = self.run_hook("Stop", stop, env, ROOT / "docs")
            self.assertEqual(r.returncode, 0)
            self.assertEqual(r.stdout.strip(), "")                  # 生きものの質問でない → 通す
            stop2 = json.dumps({"session_id": "c1", "turn_id": "u1", "transcript_path": None, "last_assistant_message": "紅葉は見頃です。"},
                               ensure_ascii=False)
            p2 = json.dumps({"session_id": "c1", "turn_id": "u2", "prompt": "今週末の紅葉のおすすめは?"}, ensure_ascii=False)
            self.run_hook("UserPromptSubmit", p2, env, ROOT)
            r = self.run_hook("Stop", stop2.replace("u1", "u2"), env, ROOT)
            out = json.loads(r.stdout)
            self.assertEqual(set(out), {"decision", "reason"})
            self.assertTrue(out["reason"].startswith(MARK))
            r = self.run_hook("Stop", "{broken", env, ROOT)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, ""))
            r = self.run_hook("Stop", stop2, env, tmp)                   # リポジトリの外で動いた: 入口が見つからない → 何もせず 0
            self.assertEqual((r.returncode, r.stdout.strip()), (0, ""))


if __name__ == "__main__":
    unittest.main()
