"""指示書 weekend-page-sections 第7部・第8部(2026-12-04)。合成データ(通信しない)。
第7部: 写真つきのページを頼んだ質問の予告は、ページを作って公開する分の目安(実測 8 分 40 秒)。
第8部: 開いた質問の「広く探す」は、手元の今年の現況のある都県の外で数える。外の記録が 1 つも無いまま調べた印を付けない(--none で理由を残せば付く)。"""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import current_status as CS
from ikimonobiyori import guide_brief as GB

NOW = datetime.fromisoformat("2026-12-04T07:12:00+09:00")
BID = "b20261204-test0002"
PLACE = "横浜から行ける範囲"


class PageNotice(unittest.TestCase):
    def test_page_question_gets_the_page_estimate(self):
        N = GB.cfg()["notice"]
        page = GB.notice_texts("今週末の見どころをartifactで教えて")
        self.assertEqual(page["search"], N["texts_page"]["search"])
        self.assertIn("8〜10分", page["search"])
        self.assertIn("ページ", page["local"])
        self.assertEqual(GB.notice_texts("今週末の見どころを教えて"), N["texts"])     # ページを頼まない質問は今までどおり

    def test_words(self):
        for q in ("写真つきのページにして", "アーティファクトで", "Artifactで紅葉"):
            self.assertEqual(GB.notice_texts(q)["search"], GB.cfg()["notice"]["texts_page"]["search"], q)

    def test_rebuilt_brief_uses_the_page_text(self):
        doc = {"question": "今週末の見どころをartifactで", "research": {"targets": [], "notice": {"kind": "rebuilt", "given": False}}}
        with mock.patch.object(GB, "holds_notice", return_value=False):
            t = GB.notice_text(doc)
        N = GB.cfg()["notice"]
        self.assertEqual(t, N["texts_page"][N["rebuilt_text"]])


class Spread(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}
        d = GB.brief_dir(self.env)
        d.mkdir(parents=True, exist_ok=True)
        target = {"kind": "open_breadth", "where": PLACE, "known_prefectures": ["神奈川県", "東京都"], "todo_groups": ["埼玉・千葉・茨城", "栃木・群馬"]}
        (d / f"{BID}.json").write_text(json.dumps({"id": BID, "question": "今週末の見どころ", "now": NOW.isoformat(),
                                                   "research": {"targets": [target]}}, ensure_ascii=False), encoding="utf-8")
        self.obs = H_path = __import__("pathlib").Path(self.tmp.name) / "observations"
        H_path.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, pref, at="2026-12-04T07:13:00+09:00", subject="autumn_leaves", file=None):
        p = self.obs / (file or f"{subject}.jsonl")
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"subject": subject, "name": "試験", "prefecture": pref, "read_at": at}, ensure_ascii=False) + "\n")

    def test_only_local_records_stop_the_mark(self):
        self.add("神奈川県")
        self.add("東京都")
        why = CS.open_breadth_unspread(BID, PLACE, self.env)
        self.assertIsNotNone(why)
        self.assertIn("埼玉・千葉・茨城", why)
        self.assertIn("--none", why)

    def test_a_record_outside_the_known_prefectures_passes(self):
        self.add("神奈川県")
        self.add("栃木県")
        self.assertIsNone(CS.open_breadth_unspread(BID, PLACE, self.env))

    def test_older_records_and_backups_do_not_count(self):
        self.add("栃木県", at="2026-12-03T07:00:00+09:00")
        self.add("栃木県", file="flowers.before-stage83.jsonl")
        self.assertIsNotNone(CS.open_breadth_unspread(BID, PLACE, self.env))

    def test_unverified_spot_counts(self):
        u = __import__("pathlib").Path(self.tmp.name) / "unverified"
        u.mkdir()
        (u / "spots.jsonl").write_text(json.dumps({"name": "試験", "prefecture": "群馬県", "recorded_at": "2026-12-04T07:20:00+09:00"}, ensure_ascii=False) + "\n", encoding="utf-8")
        self.assertIsNone(CS.open_breadth_unspread(BID, PLACE, self.env))

    def test_other_targets_are_not_checked(self):
        self.assertIsNone(CS.open_breadth_unspread(BID, "三溪園", self.env))

    def test_cli_refuses_without_none_and_accepts_with_none(self):
        from ikimonobiyori import ask
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict("os.environ", self.env), mock.patch.object(ask, "_clock", return_value=NOW), redirect_stdout(out), redirect_stderr(err):
            code = ask.main(["research", "searched", "--brief", BID, "--place", PLACE])
        self.assertEqual(code, 2)
        self.assertIn("手元の都県", err.getvalue())
        with mock.patch.dict("os.environ", self.env), mock.patch.object(ask, "_clock", return_value=NOW), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), \
             mock.patch.object(CS, "note_searched", return_value={"ok": True}) as ns:
            code = ask.main(["research", "searched", "--brief", BID, "--place", PLACE, "--none", "ほかの都県は時期の外で見つからない"])
        self.assertEqual(code, 0)
        ns.assert_called_once()

    def test_spread_lists_groups_without_known_status(self):
        got = CS.open_spread({"known": [{"name": "三溪園", "prefecture": "神奈川県"}, {"name": "試験", "prefecture": "東京都"}]})
        self.assertEqual(got["known_prefectures"], ["神奈川県", "東京都"])
        self.assertNotIn("東京・神奈川", got["todo_groups"])
        self.assertIn("栃木・群馬", got["todo_groups"])

    def test_step_lines_name_the_known_prefectures_and_the_groups(self):
        t = {"where": PLACE, "max_searches": 8, "max_pages": 16, "blocked_domains": [], "known_prefectures": ["神奈川県"], "todo_groups": ["栃木・群馬"]}
        text = "\n".join(CS.open_step_lines(BID, t))
        self.assertIn("神奈川県", text)
        self.assertIn("栃木・群馬", text)


if __name__ == "__main__":
    unittest.main()


class FollowUp1204(unittest.TestCase):
    """本人の返事(2026-12-04): 紅葉の見どころの経路・出発地の地域の外の今年の現況・Codex の手順書。"""

    def test_topic_cards_are_not_places(self):
        from ikimonobiyori import highlights as HL
        cards = [{"place": "紅葉", "place_aliases": ["モミジ"]}, {"place": "紅葉一般", "place_aliases": ["黄葉"]}, {"place": "試験高原", "place_aliases": []}]
        self.assertEqual(HL.places("今週末の紅葉の見どころ", cards), [])
        self.assertFalse(HL.is_place_dated("今週末の紅葉の見どころ", cards))
        self.assertEqual([p["name"] for p in HL.places("今週末の試験高原の見どころ", cards)], ["試験高原"])

    def test_group_of(self):
        self.assertEqual(CS.group_of("千葉県"), "埼玉・千葉・茨城")
        self.assertIsNone(CS.group_of(None))

    def _brief(self, known):
        return {"origin": "横浜", "question": "今週末の見どころ", "dates": {"today": "2026-12-04"}, "now": NOW.isoformat(),
                "candidates": [{"name": "試験寺", "prefecture": "神奈川県"}, {"name": "試験沼", "prefecture": "千葉県"}],
                "current_status": {"open": {"known": known}}, "facts": [], "cards": []}

    def _errs(self, draft, brief):
        from ikimonobiyori import guide_verify as GV
        c = GV.cfg()
        parsed = GV.parse_draft(draft, c)
        return GV.open_spread_errors(parsed, GV.sentences(parsed["body"], c), brief, c)

    def test_draft_with_only_home_places_is_stopped(self):
        known = [{"name": "試験寺", "prefecture": "神奈川県"}, {"name": "試験沼", "prefecture": "千葉県"}]
        e = self._errs("## 紅葉\n- **試験寺**: 見頃です。\n", self._brief(known))
        self.assertEqual([x["code"] for x in e], ["open_spread_missing"])
        self.assertIn("試験沼", e[0]["fix"])
        self.assertEqual(self._errs("## 紅葉\n- **試験寺**: 見頃です。\n- **試験沼**: 白鳥が来ています。\n", self._brief(known)), [])

    def test_no_outside_record_no_error(self):
        known = [{"name": "試験寺", "prefecture": "神奈川県"}]
        self.assertEqual(self._errs("## 紅葉\n- **試験寺**: 見頃です。\n", self._brief(known)), [])

    def test_caution_lines_do_not_count(self):
        known = [{"name": "試験寺", "prefecture": "神奈川県"}, {"name": "試験沼", "prefecture": "千葉県"}]
        e = self._errs("## 紅葉\n- **試験寺**: 見頃です。\n\n## 注意\n- **試験沼**: 駐車場は混みます。\n", self._brief(known))
        self.assertEqual([x["code"] for x in e], ["open_spread_missing"])

    def test_unranked_current_candidate_is_not_labelled_typical(self):
        line = GB._cand_md({"rank": None, "basis": "current", "subject": "birds", "name": "試験沼", "prefecture": "千葉県", "city": "印西市",
                            "group": "埼玉・千葉・茨城", "current_state": "状態不明", "current_date": "2026-11-29", "distance_km": 63,
                            "distance_text": "直線で約63km", "reasons": ["手元に今年の現況がある(開いた質問)"]})
        self.assertIn("今年の現況あり・埼玉・千葉・茨城", line)
        self.assertIn("11/29時点", line)
        self.assertNotIn("例年の目安", line)

    def test_codex_instruction(self):
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        for p in ("AGENTS.md", "CLAUDE.md"):
            self.assertIn("公開の前の確かめを必ず通す", (root / p).read_text(encoding="utf-8"), p)


class RecordOutDirDefault(unittest.TestCase):
    """本人の決定 2026-12-04: ask record の --out-dir を省いたらデータ置き場(IKIMONOBIYORI_DATA_DIR)に書く。"""

    def test_record_without_out_dir_writes_to_the_data_dir(self):
        from pathlib import Path
        from ikimonobiyori import ask
        with tempfile.TemporaryDirectory() as d:
            env = {"IKIMONOBIYORI_DATA_DIR": d}
            batch = Path(d) / "reads.json"
            batch.write_text(json.dumps([{"subject": "autumn_leaves", "name": "試験の渓谷", "prefecture": "神奈川県", "city": "試験市",
                                          "state": "見頃", "state_date": "2026-12-03", "url": "https://example.org/news",
                                          "publisher": "試験市観光協会", "source_class": "official"}], ensure_ascii=False), encoding="utf-8")
            seen = {}
            real = ask.Flow

            def spy(out_dir, **kw):
                seen["out_dir"] = out_dir
                return real(out_dir, **kw)
            with mock.patch.dict("os.environ", env), mock.patch.object(ask, "Flow", side_effect=spy), \
                 redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                code = ask.main(["record", "--batch", str(batch)])
            self.assertEqual(code, 0)
            self.assertEqual(Path(seen["out_dir"]), Path(d))

    def test_instructions_say_so(self):
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        for p in ("AGENTS.md", "CLAUDE.md", ".claude/skills/ikimono-weekend/SKILL.md"):
            self.assertIn("`--out-dir` を省くとデータ置き場に書く", (root / p).read_text(encoding="utf-8"), p)
