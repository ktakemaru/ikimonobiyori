"""2026-12-03(予告が早すぎた件。指示書 night-20261203 第1部): 読み直し・調べるを済ませてから予告して答える。合成データ(通信しない)。
1. ask brief の標準出力の 4 行目「次にすること」 2. 資料の節の順番と予告の行 4. 照合(作り直す前の資料の読み直したページ) 5. 足りないもの"""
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
from ikimonobiyori import current_status as CS
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_verify as GV
from ikimonobiyori import observations as O

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 3, 10, 0, tzinfo=JST)
Q = "今週末、ハクチョウが見られる場所は?(作り物)"
URL = "https://example.jp/test-swan/current"
PAGE = {"url": URL, "name": "試験の白鳥の沼", "subject": "birds", "result": "changed", "publisher": "試験の町", "text_path": "x.txt"}


def _notice(kind):
    t = GB.cfg()["notice"]["texts"]
    return {"kind": kind, "text": t.get(kind)}


def _doc(targets=(), pages=(), kind="local"):
    return {"research": {"targets": list(targets), "notice": _notice(kind)},
            **({"auto_refresh": {"pages": list(pages)}} if pages else {})}


class _DataDir(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ikimono-refresh-first-")
        self.env = mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def save(self, doc):
        d = GB.brief_dir()
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{doc['id']}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        return doc


class NextStepAndNotice(unittest.TestCase):
    """1・2: 節があるあいだは予告を出さず、標準出力の 4 行目で片づけることを先に言う。節が無いときだけ予告の文。"""

    def test_refresh_section_comes_first(self):
        d = _doc(pages=[PAGE], kind="local")
        self.assertEqual(GB.next_step_line(d), "次にすること: 予告の前に: 読み直したページ 1 件を記録して資料を作り直す")
        self.assertIn("- 予告: まだ出さない。", GB.notice_md_line(d)[0])
        self.assertIn("「読み直したページ」", GB.notice_md_line(d)[0])
        self.assertIsNone(GB.notice_text(d))

    def test_research_and_refresh(self):
        d = _doc(targets=[{"kind": "open_breadth"}, {"kind": "species_card"}], pages=[PAGE, dict(PAGE, url=URL + "2")], kind="search")
        # 2026-12-03 利用者の決定(決めてほしいこと 3 のイ): 先に読み直したページだけを記録して作り直し、調べるは作り直した資料の予告のあと
        self.assertEqual(GB.next_step_line(d), "次にすること: 予告の前に: 読み直したページ 2 件を記録して資料を作り直す(調べる 2 件は、作り直した資料で予告を出してから調べる)")
        self.assertIn("節「読み直したページ」を記録して", GB.notice_md_line(d)[0])
        self.assertIn("節「調べる」はまだ調べない", GB.notice_md_line(d)[0])
        self.assertNotIn("分ほどかかります", GB.notice_md_line(d)[0])

    def test_unchanged_pages_do_not_hold_the_notice(self):
        d = _doc(pages=[dict(PAGE, result="unchanged"), dict(PAGE, result="failed")])
        self.assertEqual(GB.pending_sections(d), [])
        self.assertEqual(GB.next_step_line(d), "次にすること: 資料を最後まで読み、予告「手元の情報で答えます。1 分半ほどかかります。」の 1 行を出してから下書きを書く")
        self.assertIn("「手元の情報で答えます。1 分半ほどかかります。」", GB.notice_md_line(d)[0])

    def test_rebuilt_without_sections_gives_the_notice(self):
        # 2026-12-03 利用者の決定 2: 調べたあとに作り直した資料ではじめて出す予告は「調べた結果をまとめて答えます。」(目安は手元の情報の値)
        d = _doc(kind="rebuilt")
        self.assertEqual(GB.notice_text(d), "調べた結果をまとめて答えます。1 分半ほどかかります。")
        self.assertIn("調べたあとに作り直した資料", GB.notice_md_line(d)[0])
        self.assertIn("予告「調べた結果をまとめて答えます。1 分半ほどかかります。」", GB.next_step_line(d))

    def test_without_notice_plain_line(self):
        self.assertEqual(GB.next_step_line({"id": "b-x"}), "次にすること: 資料を最後まで読んで下書きを書く")

    def test_cli_prints_fourth_line_after_paths(self):
        doc = dict(_doc(pages=[PAGE]), id="b-x")
        out = io.StringIO()
        with mock.patch.object(GB, "build_refreshed", lambda q, **kw: doc), mock.patch.object(GB, "save", lambda d: ("j.json", "m.md")), \
                redirect_stdout(out):
            self.assertEqual(ask.main(["brief", Q, "--now", NOW.isoformat(), "--no-refresh"]), 0)
        lines = out.getvalue().strip().splitlines()
        self.assertEqual(lines[:3], ["b-x", "j.json", "m.md"])         # コンシェルが読む 2 行目(JSON のパス)は変わらない
        self.assertEqual(lines[3], "次にすること: 予告の前に: 読み直したページ 1 件を記録して資料を作り直す")


class SectionOrder(_DataDir):
    """2: 「読み直したページ」「調べる」の節は「候補と順位」より前(ヘッダのすぐ後)。"""

    def test_sections_before_candidates(self):
        doc = GB.build("梅の名所と見頃は?", now=NOW)
        doc["auto_refresh"] = {"pages": [PAGE]}
        doc["research"]["targets"] = [{"what": "梅", "where": "横浜から行ける範囲", "why": "試験", "kind": "open_breadth", "search_words": "梅", "known": [], "max_searches": 8, "max_pages": 16, "blocked_domains": [], "read_first": []}]
        md = GB.render_md(doc)
        head = md.split("\n## ")[0]
        self.assertIn("- 予告: まだ出さない。", head)
        a, b = md.index("## 読み直したページ"), md.index("## 調べる")
        c = md.index("## 候補と順位") if "## 候補と順位" in md else md.index("## 確かめた事実")
        self.assertLess(a, b)
        self.assertLess(b, c)
        self.assertEqual(md.count("## 読み直したページ"), 1)
        self.assertEqual(md.count("## 調べる"), 1)


class PreviousRefresh(_DataDir):
    """4・5: 同じ質問の前の資料に読み直したページ(changed)があったのに、記録しないまま作り直した資料で答えない。"""

    def setUp(self):
        super().setUp()
        self.prev = self.save({"id": "b20261203-00000001", "question": Q, "now": NOW.isoformat(), "facts": [],
                               "auto_refresh": {"pages": [PAGE]}})
        self.cur = self.save({"id": "b20261203-00000002", "question": Q, "now": (NOW + timedelta(minutes=5)).isoformat(),
                              "facts": [], "current_status": {"places": []}})

    def errors(self, brief=None):
        return CS.previous_refresh_errors(brief or self.cur, None, GB.cfg(), GV._err)

    def _record(self, at):
        rec = {"subject": "birds", "name": "試験の白鳥の沼", "city": "試験町", "prefecture": "千葉県", "state": "飛来",
               "state_date": "2026-12-02", "state_date_text": "12月2日", "url": URL, "publisher": "試験の町",
               "source_class": "official", "basis": "page"}
        r = O.record([rec], now=at)
        self.assertFalse(r["rejected"], r)

    def test_unrecorded_fails(self):
        e = self.errors()
        self.assertEqual([x["code"] for x in e], ["refresh_not_recorded_before_rebuild"])
        self.assertIn("b20261203-00000001", e[0]["detail"])
        self.assertIn("試験の白鳥の沼", e[0]["detail"])
        self.assertIn("ask record", e[0]["fix"])

    def test_same_check_runs_in_verify(self):
        # ask verify(フックの無い環境でも同じコマンド)が呼ぶ照合の入口から
        e = CS.current_status_errors([], "", self.cur, GB.cfg(), None, GV._err)
        self.assertIn("refresh_not_recorded_before_rebuild", [x["code"] for x in e])

    def test_recorded_after_prev_passes(self):
        self._record(NOW + timedelta(minutes=2))
        self.assertEqual(self.errors(), [])

    def test_recorded_before_prev_still_fails(self):
        self._record(NOW - timedelta(hours=1))
        self.assertEqual(len(self.errors()), 1)

    def test_searched_none_passes(self):
        CS.note_searched(self.prev["id"], "試験の白鳥の沼", found=False, reason="新しい情報なし", now=NOW + timedelta(minutes=3))
        self.assertEqual(self.errors(), [])

    def test_other_question_or_outside_window(self):
        other = dict(self.cur, id="b20261203-00000003", question="別の質問")
        self.assertEqual(self.errors(self.save(other)), [])
        late = dict(self.cur, id="b20261203-00000004", now=(NOW + timedelta(hours=3)).isoformat())
        self.assertEqual(self.errors(self.save(late)), [])

    def test_first_brief_itself_is_not_a_rebuild(self):
        self.assertIsNone(CS.previous_brief(self.prev))
        self.assertEqual(self.errors(self.prev), [])

    def test_missing_when_record_not_in_rebuilt_facts(self):
        self._record(NOW + timedelta(minutes=2))
        line = CS.rebuilt_missing(self.cur)
        self.assertIsNotNone(line)
        self.assertTrue(line.startswith("記録した現況が資料に入らなかった"))
        self.assertIn(URL, line)
        with_fact = dict(self.cur, facts=[{"id": "f1", "url": URL}])
        self.assertIsNone(CS.rebuilt_missing(with_fact))

    def test_no_missing_without_record(self):
        self.assertIsNone(CS.rebuilt_missing(self.cur))      # 記録が無ければ「入らなかった」ではない(照合が止める)

    def test_build_refreshed_adds_missing(self):
        self._record(NOW + timedelta(minutes=2))
        base = {"id": self.cur["id"], "question": Q, "now": self.cur["now"], "facts": [], "missing": ["前から"]}
        with mock.patch.object(GB, "build", lambda *a, **k: json.loads(json.dumps(base))):
            doc = GB.build_refreshed(Q, now=NOW + timedelta(minutes=5), no_refresh=True)
        self.assertEqual(doc["missing"][0], "前から")
        self.assertTrue(doc["missing"][-1].startswith("記録した現況が資料に入らなかった"))


if __name__ == "__main__":
    unittest.main()
