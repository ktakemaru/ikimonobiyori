"""指示書 weekend-page-sections(2026-12-04): 「今週末の見どころ」の写真つきページ(総合ページ)の直し。合成データ(通信しない)。
第2部 写真は項目のすぐ下(先頭にまとめない) / 第3部 本文で中心の種の写真を先に・取れなければ代わりと分かる書き方 /
第4部 本文に出ない種・出典を出さない / 第5部 公開前の自動の確かめ / 第6部 作り直したときの返事"""
import json
import re
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import answer_page as APG
from ikimonobiyori import guide_answer_page as GAP
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_photos as GP
from ikimonobiyori import guide_verify as GV

NOW = datetime.fromisoformat("2026-12-04T10:00:00+09:00")
BID = "b20261204-test0001"

TEXT = ("12月3日時点で、試験の庭園のもみじが見頃です。冬鳥の観察も楽しめます。\n\n"
        "## 紅葉\n- **試験の庭園**(直線で約6km): 12月3日時点で見ごろです。\n"
        "- **試験寺**(直線で約18km): もみじやイチョウが見頃です。境内のもみじも見頃です。\n\n"
        "## 花\n- **試験公園**(直線で約22km): 温室でカリアンドラが開花中です。門の付近のサザンカも開花中でした。\n\n"
        "## 野鳥\n- **試験干潟**(直線で約22km): 12月3日には40種の野鳥が確認されています。冬鳥は北から渡ってきます。\n\n"
        "## 注意\n- 試験山の道は一方通行です。\n\n"
        "出典\n・試験の庭園の会(12/3時点、公式) https://example.org/garden\n"
        "・試験干潟の会(12/3時点、公式) https://example.org/tideland\n"
        "・試験河川事務所(11/11に確認、公式) https://example.org/river\n")

CANDS = {
    "autumn_leaves": [{"name": "試験の庭園", "tree_species": []}, {"name": "試験寺", "tree_species": []}],
    "flowers": [{"name": "試験の庭園", "flower_kinds": ["菊"]},                       # 紅葉の項目に出る名所の花の種類(キク)は数えない
                {"name": "試験公園", "flower_kinds": ["サザンカ"], "current": {"kind": "カリアンドラ"}}],
    "birds": [{"name": "試験干潟", "park_birds": [{"name": "ハシビロガモ"}, {"name": "カワセミ"}]}],
}
TABLE = {n: {"name": n, "taxon_id": i} for i, n in enumerate(["イロハモミジ", "イチョウ", "サザンカ", "ハシビロガモ", "カワセミ", "キク", "カリアンドラ"], start=1)}


class Base(unittest.TestCase):
    have = {"イロハモミジ", "イチョウ", "サザンカ", "ハシビロガモ", "カワセミ", "キク"}       # カリアンドラは写真なし

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}
        by_id = {r["taxon_id"]: n for n, r in TABLE.items()}

        def load_photo(tid, env=None, policy=None):
            n = by_id.get(tid)
            if n not in self.have:
                return None
            return ({"image_type": "jpeg", "license": "cc-by", "attribution": "A"}, b"\xff\xd8\xff" + n.encode("utf-8") * 20)
        self.p1 = mock.patch.object(GP, "load_table", return_value=TABLE)
        self.p2 = mock.patch.object(GP, "load_photo", side_effect=load_photo)
        self.p1.start()
        self.p2.start()

    def tearDown(self):
        self.p1.stop()
        self.p2.stop()
        self.tmp.cleanup()

    def save(self, text=TEXT, cands=CANDS, cited=("F001", "F002", "K001"), saved="2026-12-04T09:00:00+09:00", question="今週末の見どころをartifactで教えて"):
        p = GV.last_guide_path(self.env)
        p.parent.mkdir(parents=True, exist_ok=True)
        doc = {"saved_at": saved, "brief": BID, "question": question, "text": text}
        if cited is not None:
            doc["cited"] = list(cited)
        p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        d = GB.brief_dir(self.env)
        (d / f"{BID}.work").mkdir(parents=True, exist_ok=True)
        (d / f"{BID}.work" / "facts.json").write_text(json.dumps({"subjects": {sj: {"candidates": cs} for sj, cs in cands.items()}}, ensure_ascii=False), encoding="utf-8")
        (d / f"{BID}.json").write_text(json.dumps({
            "id": BID, "question": question, "subjects": list(cands), "intent": "plan", "route": "plan", "candidates": [],
            "facts": [{"id": "F001", "url": "https://example.org/garden"}, {"id": "F002", "url": "https://example.org/tideland"}],
            "cards": [{"id": "K001", "url": "https://example.org/river"}]}, ensure_ascii=False), encoding="utf-8")
        return GAP.newest(NOW, self.env)

    def make(self, **kw):
        r = GAP.make(self.save(**kw), NOW, self.env, fetch=False)
        return r, Path(r["path"]).read_text(encoding="utf-8")


def sections(html):
    """→ {見出し: [写真の種]}(先頭は None)。"""
    parts = GAP.page_parts(html)
    out = {None: re.findall(r'aria-label="([^"]*)"', parts["head"])}
    for s in parts["sections"]:
        out[s["heading"]] = re.findall(r'aria-label="([^"]*)"', s["html"])
    return out


class PhotosUnderTheirSection(Base):
    """第2部: 総合ページの写真は、その種の名前が出る項目の中(項目の最後)。先頭・別の項目に出さない。"""

    def test_each_photo_is_in_the_section_that_names_it(self):
        r, html = self.make()
        got = sections(html)
        self.assertEqual(got[None], [])                                    # 先頭にまとめない
        self.assertEqual(got["紅葉"], ["イロハモミジ", "イチョウ"])
        self.assertEqual(got["花"], ["サザンカ"])
        self.assertEqual(got["注意"], [])
        self.assertTrue(r["check"]["ok"], r["check"])
        i_text, i_photo, i_next = html.index("境内のもみじも見頃"), html.index('aria-label="イロハモミジ"'), html.index("<h2>花</h2>")
        self.assertTrue(i_text < i_photo < i_next)

    def test_every_photo_species_is_named_in_its_section_or_labelled(self):
        _r, html = self.make()
        parts = GAP.page_parts(html)
        for s in parts["sections"]:
            text = GAP._section_text(s["html"])
            for n in re.findall(r'aria-label="([^"]*)"', s["html"]):
                words = {"イロハモミジ": ["もみじ"]}.get(n, [n])
                self.assertTrue(any(w in text for w in words), (s["heading"], n))   # 2026-12-12 続き(§3): 本文に出ない種の写真は無い(「本文に種の名前は出ていません」の形はやめた)

    def test_birds_without_names_get_no_photos(self):
        """2026-12-12 続き(指示書 page-layout-followup §3。本人の決定): 本文に鳥の名前が無い項目に、名所の記録の鳥を足さない。
        (以前は test_birds_without_names_stay_in_the_bird_section_with_a_note。記録の鳥を「本文に種の名前は出ていません」と添えて載せていた)"""
        _r, html = self.make()
        got = sections(html)
        self.assertEqual(got["野鳥"], [])
        self.assertNotIn("ハシビロガモ", html)
        self.assertNotIn("本文に種の名前は出ていません", html)

    def test_single_theme_page_keeps_the_old_layout(self):
        text = "はじめの文。\n\n## 谷\n谷ではイチョウが見られます。\n\n## 次\n次の文。"
        self.assertIsNone(GAP.section_plan({"text": text, "brief": BID}, self.env))
        doc = {"route": "guide", "text": text, "species": ["イチョウ", "ブナ"], "markdown": True, "title": "題",
               "species_words": {}, "stop_headings": ["出典"]}
        html, _l, shown = APG.build(doc, photo_for=lambda n: ({"image_type": "jpeg"}, n.encode("utf-8") * 10),
                                    photo_credit=lambda m: "撮影 A", csp="default-src 'none'", max_bytes=None)
        self.assertLess(html.index("谷ではイチョウ"), html.index('aria-label="イチョウ"'))
        self.assertLess(html.index('aria-label="ブナ"'), html.index("はじめの文"))   # 今までどおり: どの段落にもない種は本文の前
        self.assertEqual([n for n, _ in shown], ["イチョウ", "ブナ"])


class CenterSpeciesFirst(Base):
    """第3部: 本文で中心の種(もみじ → イロハモミジ・カリアンドラ)を先に。取れなければ代わりと分かる書き方。"""

    def test_momiji_hiragana_is_iroha_momiji_and_comes_first(self):
        plan = GAP.section_plan(self.save(), self.env)
        koyo = next(s for s in plan["sections"] if s["heading"] == "紅葉")
        self.assertEqual(koyo["center"], "イロハモミジ")
        self.assertEqual([x["name"] for x in koyo["species"]], ["イロハモミジ", "イチョウ"])

    def test_kind_from_the_record_is_a_species_word(self):
        plan = GAP.section_plan(self.save(), self.env)
        hana = next(s for s in plan["sections"] if s["heading"] == "花")
        self.assertEqual(hana["center"], "カリアンドラ")
        self.assertEqual([x["name"] for x in hana["species"]], ["カリアンドラ", "サザンカ"])

    def test_substitute_is_said(self):
        _r, html = self.make()
        self.assertIn(GAP.sec_cfg()["substitute_note"].format(shown="サザンカ", center="カリアンドラ"), html)
        self.assertNotIn("写真が取れなかった種", html)                       # 2026-12-12(指示書 page-layout-20261212 §3-6): ページに出さず、作業の記録へ
        self.assertEqual(_r["omitted"]["no_photo"], ["カリアンドラ"])

    def test_center_with_photo_needs_no_note(self):
        self.have = self.have | {"カリアンドラ"}
        _r, html = self.make()
        self.assertEqual(sections(html)["花"], ["カリアンドラ", "サザンカ"])
        self.assertNotIn("の写真は取れませんでした", html)

    def test_momiji_inside_a_place_name_is_not_counted(self):
        text = TEXT.replace("- **試験寺**(直線で約18km): もみじやイチョウが見頃です。境内のもみじも見頃です。",
                            "- **試験もみじ回廊**(直線で約18km): イチョウが見頃です。")
        cands = {**CANDS, "autumn_leaves": CANDS["autumn_leaves"] + [{"name": "試験もみじ回廊"}]}
        plan = GAP.section_plan(self.save(text=text, cands=cands), self.env)
        koyo = next(s for s in plan["sections"] if s["heading"] == "紅葉")
        self.assertEqual([x["name"] for x in koyo["species"]], ["イチョウ"])


class NoLeftovers(Base):
    """第4部: 写真が取れなかった種・出典は、そのページの本文に出るものだけ。作り直しで前の版を引き継がない。"""

    def test_flower_kind_of_a_place_named_under_autumn_is_not_added(self):
        _r, html = self.make()
        self.assertNotIn("キク", html)                                     # 試験の庭園は紅葉の項目に出る。花の候補の菊は足さない

    def test_no_photo_line_has_only_named_species(self):
        self.have = set()
        _r, html = self.make()
        self.assertNotIn("写真が取れなかった種", html)                       # 2026-12-12 §3-6: 作業の記録(omitted)で確かめる
        line = _r["omitted"]["no_photo"]
        self.assertEqual(sorted(line), sorted(["イロハモミジ", "イチョウ", "カリアンドラ", "サザンカ"]))   # 名所の記録の鳥・キクは名前が本文に無い

    def test_single_page_no_photo_line_skips_record_species(self):
        text = "試験の丘で花が見られます。\n\n- **試験の丘**: 例年5月\n\n出典\n・試験町 https://example.org/a"
        _r, html = self.make(text=text, cands={"flowers": [{"name": "試験の丘", "flower_kinds": ["菊"]}]})
        self.assertNotIn("写真が取れなかった種: キク", html)

    def test_knowledge_sources_are_split(self):
        _r, html = self.make()
        i_src, i_know = html.index("<h2>出典</h2>"), html.index("<h2>知識の出典</h2>")
        self.assertLess(i_src, html.index("https://example.org/garden"))
        self.assertLess(i_know, html.index("https://example.org/river"))

    def test_rebuild_does_not_carry_the_old_version(self):
        self.make()
        text2 = TEXT.replace("温室でカリアンドラが開花中です。", "").replace("## 野鳥\n", "## 野鳥\n- **試験干潟**: ハシビロガモが見られます。\n")
        text2 = text2.replace("・試験河川事務所(11/11に確認、公式) https://example.org/river\n", "")
        r, html = self.make(text=text2, cited=("F001", "F002"), saved="2026-12-04T09:30:00+09:00")
        self.assertNotIn("カリアンドラ", html)
        self.assertNotIn("example.org/river", html)
        self.assertTrue(r["check"]["ok"], r["check"])


class CheckBeforePublishing(Base):
    """第5部: 公開の前の自動の確かめ(ページの HTML を読み直して見る)。"""

    def info(self, **kw):
        return {"sections": True, "words": {"イロハモミジ": ["もみじ"], "イチョウ": ["イチョウ"], "サザンカ": ["サザンカ"], "カリアンドラ": ["カリアンドラ"]},
                "derived": {}, "allowed_urls": ["https://example.org/garden", "https://example.org/tideland", "https://example.org/river"],
                "centers": {"紅葉": "イロハモミジ", "花": "カリアンドラ"}, **kw}

    def test_made_page_passes(self):
        r, html = self.make()
        self.assertTrue(GAP.check_page(html, self.info())["ok"])
        self.assertTrue(r["check"]["ok"])

    def codes(self, html, **kw):
        return [e["code"] for e in GAP.check_page(html, self.info(**kw))["errors"]]

    def test_photo_moved_to_the_top_is_caught(self):
        _r, html = self.make()
        card = re.search(r'<ul class="photos"><li class="photo"><div class="ph ph\d+" role="img" aria-label="サザンカ">.*?</ul>', html, re.S).group(0)   # 2026-12-12 §3-7: 部品名 photos・photo。続き(§3): 記録の鳥の写真は無くなったので、本文に出るサザンカで確かめる
        moved = html.replace(card, "").replace("<h2>紅葉</h2>", card + "\n<h2>紅葉</h2>", 1)
        self.assertIn("photo_outside", self.codes(moved))

    def test_photo_in_another_section_is_caught(self):
        _r, html = self.make()
        card = re.search(r'<li class="photo"><div class="ph ph\d+" role="img" aria-label="イチョウ">.*?</li>', html, re.S).group(0)   # 2026-12-12 §3-7: 部品名 photos・photo
        moved = html.replace(card, "").replace("<h2>注意</h2>", '<ul class="photos">' + card + "</ul>\n<h2>注意</h2>", 1)
        self.assertIn("photo_outside", self.codes(moved))

    def test_no_photo_name_not_in_body_is_caught(self):
        _r, html = self.make()
        bad = html.replace("<h2>紅葉</h2>", '<p class="note">写真が取れなかった種: カリアンドラ・キク</p>\n<h2>紅葉</h2>', 1)   # 2026-12-12 §3-6: 今のページにこの行は無い。古い形のページを確かめに通す
        self.assertIn("no_photo_not_in_body", self.codes(bad))

    def test_unused_source_is_caught(self):
        _r, html = self.make()
        self.assertIn("source_not_used", self.codes(html, allowed_urls=["https://example.org/garden", "https://example.org/tideland"]))

    def test_unsaid_substitute_is_caught(self):
        _r, html = self.make()
        bad = html.replace(GAP.sec_cfg()["substitute_note"].format(shown="サザンカ", center="カリアンドラ"), "")
        self.assertIn("substitute_unsaid", self.codes(bad))

    def test_failed_page_is_not_published(self):
        with mock.patch.object(GAP, "check_page", return_value={"ok": False, "errors": [{"code": "photo_outside", "text": "イチョウの写真が、イチョウの名前の出ない項目「注意」にあります"}]}):
            self.make()
        with self.assertRaises(GAP.ReplyError):
            GAP.page_reply("https://claude.ai/artifact/AbC_12-x", NOW, self.env)
        t = GAP.page_reply(None, NOW, self.env)
        self.assertIn("公開していません", t)
        self.assertIn("イチョウの写真が", t)

    def test_cli_exit_code_and_no_reply_line(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        from ikimonobiyori import ask
        self.save()
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(GAP, "check_page", return_value={"ok": False, "errors": [{"code": "photo_outside", "text": "x"}]}), \
             mock.patch.object(ask, "_clock", return_value=NOW), mock.patch.dict("os.environ", self.env), \
             redirect_stdout(out), redirect_stderr(err):
            code = ask.main(["page"])
        self.assertEqual(code, 3)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("photo_outside", err.getvalue())


class RebuiltReply(Base):
    """第6部: 同じ質問のページを作り直したときの返事は、何を変えたかを書く(最初と同じ文にしない)。"""

    def test_first_reply_is_the_usual_text(self):
        self.make()
        t = GAP.page_reply("https://claude.ai/artifact/AbC_12-x", NOW, self.env)
        self.assertTrue(t.startswith("「"))
        self.assertIn("写真つきページです", t)

    def test_rebuilt_reply_says_what_changed(self):
        text1 = TEXT.replace("## 野鳥\n", "## 野鳥\n- **試験干潟**: 見られる鳥です。\n").replace("渡ってきます。", "渡ってきます。")
        self.make(text=text1)
        first = GAP.page_reply("https://claude.ai/artifact/AbC_12-x", NOW, self.env)
        text2 = TEXT.replace("温室でカリアンドラが開花中です。", "温室の花が開花中です。")
        self.make(text=text2, saved="2026-12-04T09:30:00+09:00")
        t = GAP.page_reply("https://claude.ai/artifact/AbC_12-x", NOW, self.env)
        self.assertNotEqual(t, first)
        self.assertIn("作り直しました", t)
        self.assertIn("カリアンドラ", t)                                    # 「写真が取れなかった種」から外した
        self.assertTrue(GAP.accepts_reply(t, NOW, self.env))
        self.assertLessEqual(len([x for x in t.split("\n") if x.strip()]), 3)   # 案内の 1〜2 行 + リンク

    def test_moved_photos_are_reported(self):
        prev = {"sections": [{"heading": "紅葉", "photos": []}, {"heading": "野鳥", "photos": []}], "head_photos": ["ハシビロガモ"], "no_photo": [], "sources": []}
        cur = {"sections": [{"heading": "紅葉", "photos": []}, {"heading": "野鳥", "photos": ["ハシビロガモ"]}], "head_photos": [], "no_photo": [], "sources": []}
        self.assertEqual(GAP.change_text(prev, cur), "ハシビロガモの写真を野鳥の項目の下に移しました。")

    def test_unchanged(self):
        s = {"sections": [{"heading": "野鳥", "photos": ["カワセミ"]}], "head_photos": [], "no_photo": [], "sources": ["https://example.org/a"]}
        self.assertEqual(GAP.change_text(s, s), GAP.cfg()["reply"]["unchanged"])

    def test_other_question_is_not_a_rebuild(self):
        self.make()
        GAP.page_reply("https://claude.ai/artifact/AbC_12-x", NOW, self.env)
        self.make(question="来週末の見どころは?", saved="2026-12-04T09:30:00+09:00")
        t = GAP.page_reply("https://claude.ai/artifact/AbC_12-x", NOW, self.env)
        self.assertIn("写真つきページです", t)


class VerifyRemembersCited(unittest.TestCase):
    """第4部・第5部: ask verify が合格した答えの印(本文で使った事実・カード)を覚える(ページの出典の確かめに使う)。"""

    def test_remember_final_keeps_cited(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"IKIMONOBIYORI_DATA_DIR": d}
            GV.remember_final("本文。", "質問", BID, NOW, env, full_text="本文。", sources_full=[], cited=["F001", "K001"])
            doc = json.loads(GV.last_guide_path(env).read_text(encoding="utf-8"))
        self.assertEqual(doc["cited"], ["F001", "K001"])


if __name__ == "__main__":
    unittest.main()


class PublishHook(Base):
    """第5部: Claude Code の公開の前のフック(合成の入力。公開はしない)。"""

    def decide(self, payload):
        from ikimonobiyori import page_publish_hook as PH
        return PH.decide(payload, self.env)

    def test_page_made_by_ask_page_passes(self):
        r, html = self.make()
        self.assertTrue(r["check"]["ok"])
        stop, _why = self.decide({"tool_name": "mcp__claude-artifacts__publish_files", "tool_input": {"files": [{"as": "index.html", "path": r["path"]}]}})
        self.assertFalse(stop)
        stop, _why = self.decide({"tool_name": "mcp__claude-artifacts__publish_version", "tool_input": {"content": html}})
        self.assertFalse(stop)

    def test_hand_edited_page_is_stopped(self):
        _r, html = self.make()
        stop, why = self.decide({"tool_name": "mcp__claude-artifacts__publish_version", "tool_input": {"content": html.replace("<h2>花</h2>", "<h2>花です</h2>")}})
        self.assertTrue(stop)
        self.assertIn("手で書き換えた", why)

    def test_failed_page_is_stopped(self):
        with mock.patch.object(GAP, "check_page", return_value={"ok": False, "errors": [{"code": "photo_outside", "text": "x"}]}):
            r, _html = self.make()
        stop, _why = self.decide({"tool_name": "mcp__claude-artifacts__publish_files", "tool_input": {"files": [{"as": "index.html", "path": r["path"]}]}})
        self.assertTrue(stop)

    def test_edit_version_of_page_parts_is_stopped_and_others_pass(self):
        stop, _ = self.decide({"tool_name": "mcp__claude-artifacts__edit_version", "tool_input": {"edits": [{"old_text": '<ul class="birds"><li class="bird">', "new_text": ""}]}})
        self.assertTrue(stop)
        stop, _ = self.decide({"tool_name": "mcp__claude-artifacts__edit_version", "tool_input": {"edits": [{"old_text": "<p>a</p>", "new_text": "<p>b</p>"}]}})
        self.assertFalse(stop)

    def test_other_pages_and_bad_input_pass(self):
        from ikimonobiyori import page_publish_hook as PH
        import io
        stop, _ = self.decide({"tool_name": "mcp__claude-artifacts__publish_version", "tool_input": {"content": "<!DOCTYPE html><p>別のページ</p>"}})
        self.assertFalse(stop)
        self.assertEqual(PH.main(io.StringIO("{not json"), self.env), 0)
        self.assertEqual(PH.main(io.StringIO(json.dumps({"tool_name": "Bash", "tool_input": {}})), self.env), 0)


class Procedure(unittest.TestCase):
    """第5部・第6部: 手順書に、公開前の確かめと「作り直して」の決まりがある(CLAUDE.md・AGENTS.md・スキルは同じ文)。"""

    def test_rules_are_written(self):
        root = Path(__file__).resolve().parents[1]
        for p in (root / "CLAUDE.md", root / "AGENTS.md", root / ".claude" / "skills" / "ikimono-weekend" / "SKILL.md"):
            s = p.read_text(encoding="utf-8")
            self.assertIn("終了コード 3 なら公開しない", s, p.name)
            self.assertIn("ページを手で直さない", s, p.name)
        g = (root / "docs" / "guide-mode.md").read_text(encoding="utf-8")
        for needle in ("できたページ(HTML)を手で書き換えない", "何を変えたか", "page_publish_check.py", "最初の返事と同じ文はくり返さない"):
            self.assertIn(needle, g)

    def test_hook_is_configured(self):
        root = Path(__file__).resolve().parents[1]
        s = json.loads((root / ".claude" / "settings.json").read_text(encoding="utf-8"))
        pre = s["hooks"]["PreToolUse"]
        self.assertTrue(any("publish_files" in h["matcher"] and "edit_version" in h["matcher"] for h in pre))
        self.assertTrue(any("page_publish_check.py" in x["command"] for h in pre for x in h["hooks"]))


class AdvisorFixes(Base):
    """見出しの中の名所の名前で総合ページにしない・資料の対象が 1 つなら総合ページにしない・来週の同じ質問は作り直しではない・返事の文は送る検査に通る。"""

    def test_place_names_in_headings_do_not_make_sections(self):
        text = "はじめ。\n\n## 試験白鳥の郷\nコハクチョウが見られます。\n\n## 試験花ガーデン\nサザンカが咲いています。\n"
        cands = {"birds": [{"name": "試験白鳥の郷"}], "flowers": [{"name": "試験花ガーデン"}]}
        self.assertIsNone(GAP.section_plan(self.save(text=text, cands=cands), self.env))

    def test_one_subject_brief_is_not_a_sections_page(self):
        cands = {"birds": CANDS["birds"]}
        self.assertIsNone(GAP.section_plan(self.save(cands=cands), self.env))

    def test_same_question_next_week_is_not_a_rebuild(self):
        self.make()
        GAP.page_reply("https://claude.ai/artifact/AbC_12-x", NOW, self.env)
        later = datetime.fromisoformat("2026-12-11T10:00:00+09:00")
        self.save(saved="2026-12-11T09:00:00+09:00")
        g = GAP.newest(later, self.env)
        GAP.make(g, later, self.env, fetch=False)
        t = GAP.page_reply("https://claude.ai/artifact/AbC_12-x", later, self.env)
        self.assertIn("写真つきページです", t)
        self.assertNotIn("作り直しました", t)

    def test_new_reply_texts_pass_the_send_check(self):
        from ikimonobiyori import final_check as FC
        self.make()
        GAP.page_reply("https://claude.ai/artifact/AbC_12-x", NOW, self.env)
        self.make(text=TEXT.replace("温室でカリアンドラが開花中です。", ""), saved="2026-12-04T09:30:00+09:00")
        t = GAP.page_reply("https://claude.ai/artifact/AbC_12-x", NOW, self.env)
        self.assertEqual(FC.run(t, now=NOW, env=self.env)["text"], t + "\n")
        with mock.patch.object(GAP, "check_page", return_value={"ok": False, "errors": [{"code": "photo_outside", "text": "イチョウの写真が、イチョウの名前の出ない項目「注意」にあります"}]}):
            self.make(saved="2026-12-04T09:40:00+09:00")
        f = GAP.page_reply(None, NOW, self.env)
        self.assertEqual(FC.run(f, now=NOW, env=self.env)["text"], f + "\n")
        for x in (t, f):
            for w in ("検査", "資料", "記録", "コマンド", "合格"):
                self.assertNotIn(w, x)
