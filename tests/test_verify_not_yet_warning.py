"""照合の警告: 咲く前の場所を、今週末のおすすめとして書いた答え(2026-12-11)。

判定は写真のページの「写真は咲いたときの姿です。」と同じ(guide_page.not_yet。現況が見頃前の花の名所)。
警告だけで、合格・不合格と終了コードは変えない。合成データ(資料と facts.json を一時フォルダに作る)。通信しない。
"""
import json
import tempfile
import unittest

import helpers as H  # noqa: F401  (通信禁止)

import test_stage75_guide as T75
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_verify as GV
from ikimonobiyori.paths import data_path

PLACE = "試験の渓谷"
DRAFT = f"{PLACE}は11/9時点で見頃です。[F001]\n寒暖差で赤が濃くなります。[K001]" + T75.PLACES


class NotYetWarning(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}
        self.brief = T75.brief()
        self.bid = self.brief["id"]
        d = GB.brief_dir(self.env)
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{self.bid}.json").write_text(json.dumps(self.brief, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def facts(self, state, raw=None, subject="flowers"):
        w = GB.brief_dir(self.env) / f"{self.bid}.work"
        w.mkdir(parents=True, exist_ok=True)
        cur = {"state": state, "state_raw": raw or state} if state else {}
        doc = {"subjects": {subject: {"candidates": [{"name": PLACE, "aliases": [], "flower_kinds": ["ヒマワリ"], "current": cur}]}}}
        (w / "facts.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

    def warns(self, draft):
        return GV.not_yet_warnings(draft, self.bid, env=self.env)

    def test_recommending_a_place_in_buds_warns_and_still_passes(self):
        self.facts("見頃前", "つぼみが膨らみ、もう少しで咲きそう")
        res = GV.run(DRAFT, self.bid, now=T75.NOW, env=self.env)
        self.assertEqual(res["status"], "PASS", res["errors"])               # 合格のまま
        self.assertTrue(res["text"])
        self.assertEqual(len(res["not_yet_warnings"]), 1)
        w = res["not_yet_warnings"][0]
        self.assertIn(PLACE, w)
        self.assertIn("現況: つぼみが膨らみ、もう少しで咲きそう", w)
        self.assertIn("「これから」として 1 行で書く", w)
        self.assertNotIn("\n", w)                                            # 1 行
        rows = [json.loads(x) for x in data_path("logs/answers.jsonl", self.env).read_text(encoding="utf-8").splitlines()]
        self.assertEqual(rows[-1]["result"], "PASS")
        self.assertEqual(rows[-1]["not_yet_warnings"], 1)                    # 回数を記録に残す(止めすぎがないかを見るため)

    def test_same_result_without_the_warning(self):
        self.facts("見頃前")
        with_w = GV.run(DRAFT, self.bid, now=T75.NOW, env=self.env)
        self.facts("見頃")
        without = GV.run(DRAFT, self.bid, now=T75.NOW, env=self.env)
        self.assertEqual(without["not_yet_warnings"], [])
        self.assertEqual((with_w["status"], with_w["text"], with_w["errors"]), (without["status"], without["text"], without["errors"]))
        rows = [json.loads(x) for x in data_path("logs/answers.jsonl", self.env).read_text(encoding="utf-8").splitlines()]
        self.assertNotIn("not_yet_warnings", rows[-1])                       # 警告の無い行は今までと同じ形

    def test_written_as_upcoming_no_warning(self):
        self.facts("見頃前")
        self.assertEqual(self.warns(f"{PLACE}はこれから咲きます。" + T75.PLACES), [])
        self.assertEqual(self.warns(f"{PLACE}のひまわりは、まだ咲いていません。" + T75.PLACES), [])
        self.assertEqual(self.warns(f"## これから\n{PLACE}のひまわり(12月下旬ころ)。" + T75.PLACES), [])

    def test_mentioned_once_as_upcoming_and_once_as_recommended_warns(self):
        self.facts("見頃前")
        self.assertEqual(len(self.warns(f"{PLACE}のひまわりが今週末のおすすめです。\n## これから\n{PLACE}はこれから。" + T75.PLACES)), 1)

    def test_place_in_season_or_unknown_or_other_subject_no_warning(self):
        for st in ("見頃", "見頃過ぎ", None):
            self.facts(st)
            self.assertEqual(self.warns(DRAFT), [], st)
        self.facts("見頃前", subject="autumn_leaves")
        self.assertEqual(self.warns(DRAFT), [])

    def test_place_only_in_the_places_list_or_sources_no_warning(self):
        self.facts("見頃前")
        self.assertEqual(self.warns("試験の丘の梅が見頃です。" + T75.PLACES), [])     # 名前は場所の一覧にだけ

    def test_command_prints_one_line_to_stderr_and_exit_code_stays_0(self):
        import contextlib
        import io
        import os
        from unittest import mock
        from ikimonobiyori import ask
        self.facts("見頃前", "つぼみ")
        p = os.path.join(self.tmp.name, "draft.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write(DRAFT)
        raw, err = io.BytesIO(), io.StringIO()
        out = io.TextIOWrapper(raw, encoding="utf-8")            # 答えは sys.stdout.buffer に書かれる
        with mock.patch.dict(os.environ, self.env), mock.patch.object(ask, "_clock", return_value=T75.NOW), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ask.main(["verify", p, "--brief", self.bid])
        self.assertEqual(code, 0)
        lines = err.getvalue().splitlines()
        self.assertEqual(len(lines), 1, err.getvalue())
        self.assertTrue(lines[0].startswith("注意: [not_yet_recommended] 試験の渓谷(現況: つぼみ)"))
        out.flush()
        sent = raw.getvalue().decode("utf-8")
        self.assertIn("試験の渓谷", sent)
        self.assertNotIn("注意", sent)                                       # 送る文(標準出力)には混ざらない

    def test_fail_report_shows_it_as_a_note(self):
        res = {"status": "FAIL", "checked": 1, "marked": 0, "attempt": 1, "errors": [],
               "warnings": ["[not_yet_recommended] 試験の渓谷(現況: 見頃前)を…"]}
        self.assertIn("注意: [not_yet_recommended] 試験の渓谷", GV.report(res))


if __name__ == "__main__":
    unittest.main()
