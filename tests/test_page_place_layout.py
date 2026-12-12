"""指示書 page-layout-20261212(本人の決定 2026-12-12): 写真つきページの並びを「場所ごと」にする。合成データ(通信しない)。

並び: 見出し(題)→ 導入文 → 場所ごとのブロック(場所名・補足・状況の文・その場所の写真)→ これから → 注意 → 出典。
写真は、その場所の文に名前の出る種だけ(文の順)。本文に出ない種(名所の記録の花の種類など)・確かめられていない場所の種は載せない。
同じ種は最初の場所だけ。上限は場所ごと(8)・全体(20)で、各場所に最低 1 枚。上限・写真なしの種はページに出さず作業の記録へ。
入力は 2026-12-12 の答え(「今週のおすすめを教えて、artifactにして」)の形を、場所の名前を変えて手で作ったもの。"""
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
from ikimonobiyori import page_publish_hook as HOOK

NOW = datetime.fromisoformat("2026-12-12T18:00:00+09:00")
BID = "b20261212-test0001"
BIRDS = ["ハシビロガモ", "マガモ", "ホシハジロ", "カンムリカイツブリ", "ミサゴ", "オオタカ", "カワセミ", "ジョウビタキ"]

TEXT = ("今日(12/12・土)と明日の週末は、冬鳥でにぎわう水辺と、ツバキの花がおすすめです。\n\n"
        "## 今週末のおすすめ\n\n"
        "- **試験野鳥公園**(横浜から直線で約22km) — 12月12日、40種の野鳥を確かめました。ハシビロガモ・マガモ・ホシハジロなどのカモ類に、"
        "カンムリカイツブリ、ミサゴやオオタカ、カワセミ、ジョウビタキも入っています。\n"
        "- **試験花の国**(直線で約28km) — 12月11日時点で、県木の広場の立寒椿が見頃です。つばき園では中京美人が咲いています。\n"
        "- **試験園**(直線で約6km) — 12月3日時点では、園内各所で紅葉が見頃でした。\n"
        "- **試験寺**(直線で約18km) — 12月3日時点では、半僧坊方面のもみじやイチョウが見頃でした。\n"
        "- **試験白鳥の郷**(千葉県・直線で約63km) — 11月29日時点で、これまでの最大の飛来数は86羽と示されていました。\n\n"
        "カモ類やハクチョウが見られるのは、冬鳥が初冬に北から渡ってきて、日本で冬を過ごすからです。\n\n"
        "## これから\n\n"
        "- **試験冬のひまわり**(試験の川の公園) — 12月8日時点では、ひまわりのつぼみがふくらんでいました。\n\n"
        "## 注意\n\n"
        "- 野鳥には近づきすぎず、追い立てないようにしましょう。\n"
        "- 1件は読めなかったため、確かめられていません(対象: 試験桜山公園の冬桜の開花状況)。\n\n"
        "出典\n・試験の会(12/12時点、公式) https://example.org/a\n")

CANDS = {
    "flowers": [{"name": "試験花の国", "flower_kinds": ["コスモス", "ツバキ"], "current": {"kind": "タチカンツバキ", "state": "見頃"}}],
    "birds": [{"name": "試験野鳥公園", "park_birds": [{"name": "ハシビロガモ"}, {"name": "ホシハジロ"}, {"name": "カンムリカイツブリ"}, {"name": "オオタカ"}]}],
    "autumn_leaves": [{"name": "試験園", "tree_species": []}, {"name": "試験寺", "tree_species": []}],
}
NAMES = BIRDS + ["ツバキ", "カンツバキ", "コスモス", "イロハモミジ", "イチョウ", "コハクチョウ", "ヒマワリ", "フユザクラ"]
TABLE = {n: {"name": n, "taxon_id": i} for i, n in enumerate(NAMES + [f"試験鳥{k:02d}" for k in range(1, 30)], start=1)}


class Base(unittest.TestCase):
    no_photo = {"カンツバキ"}                                     # 2026-12-12 と同じ: カンツバキは写真が無い

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}
        by_id = {r["taxon_id"]: n for n, r in TABLE.items()}

        def load_photo(tid, env=None, policy=None):
            n = by_id.get(tid)
            if n is None or n in self.no_photo:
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

    def save(self, text=TEXT, cands=CANDS, question="今週のおすすめを教えて、artifactにして"):
        p = GV.last_guide_path(self.env)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"saved_at": "2026-12-12T17:58:00+09:00", "brief": BID, "question": question, "text": text, "cited": ["F001"]},
                                ensure_ascii=False), encoding="utf-8")
        d = GB.brief_dir(self.env)
        (d / f"{BID}.work").mkdir(parents=True, exist_ok=True)
        (d / f"{BID}.work" / "facts.json").write_text(json.dumps({"subjects": {sj: {"candidates": cs} for sj, cs in cands.items()}}, ensure_ascii=False), encoding="utf-8")
        names = [c["name"] for cs in cands.values() for c in cs] + ["試験白鳥の郷", "試験冬のひまわり", "試験桜山公園"]
        (d / f"{BID}.json").write_text(json.dumps({
            "id": BID, "question": question, "subjects": list(cands), "intent": "plan", "route": "plan",
            "dates": {"today": "2026-12-12", "periods": [["2026-12-12", "2026-12-13"]]},
            "candidates": [{"name": n} for n in names],
            "unread_sources": {"items": [{"target": "試験桜山公園の冬桜の開花状況", "url": "https://example.org/sakurayama"}]},
            "facts": [{"id": "F001", "url": "https://example.org/a"}], "cards": []}, ensure_ascii=False), encoding="utf-8")
        return GAP.newest(NOW, self.env)

    def make(self, **kw):
        r = GAP.make(self.save(**kw), NOW, self.env, fetch=False)
        return r, Path(r["path"]).read_text(encoding="utf-8")


def places(html):
    """→ {場所名: [写真の種]}(ページの順)。"""
    out = {}
    for m in re.finditer(r'<section class="place">(.*?)</section>', html, re.S):
        name = re.search(r"<h3>(.*?)</h3>", m.group(1)).group(1)
        out[name] = re.findall(r'aria-label="([^"]*)"', m.group(1))
    return out


class Order(Base):
    """テスト 1: <h1> → 導入文 → 最初の <h2>。導入文より前に写真の並びが無い。"""

    def test_title_lead_then_first_heading(self):
        _r, html = self.make()
        i_h1, i_lead, i_h2 = html.index("<h1>"), html.index('<p class="lead">今日(12/12・土)'), html.index("<h2>")
        self.assertTrue(i_h1 < i_lead < i_h2)
        self.assertNotIn('<ul class="photos">', html[:i_lead])
        self.assertLess(html.index("写真は種の代表写真で"), i_h2)                     # 注記は導入文のあと
        self.assertLess(i_lead, html.index("写真は種の代表写真で"))

    def test_sections_keep_their_order(self):
        _r, html = self.make()
        heads = re.findall(r"<h2>(.*?)</h2>", html)
        self.assertEqual(heads, ["おすすめの場所", "これから", "注意", "出典"])
        self.assertEqual(list(places(html)), ["試験野鳥公園", "試験花の国", "試験園", "試験寺", "試験白鳥の郷", "試験冬のひまわり"])


class PlacesAndPhotos(Base):
    """テスト 2・6: 各場所のブロックには、その場所の文に出る種の写真だけ(文の順)。同じ種は最初の場所だけ。"""

    def test_each_place_has_its_own_species_in_text_order(self):
        r, html = self.make()
        got = places(html)
        self.assertEqual(got["試験野鳥公園"], BIRDS)                                # 文の順(マガモは 2 番目・ミサゴはオオタカの前)
        self.assertEqual(got["試験寺"], ["イロハモミジ", "イチョウ"])               # 本文の「もみじ」はイロハモミジ
        self.assertEqual(got["試験白鳥の郷"], ["ハクチョウ"])                       # 文に種の名前が無い: 場所の名前の「白鳥」(写真は代表のコハクチョウ)
        self.assertEqual(got["試験冬のひまわり"], ["ヒマワリ"])                     # これからの節も同じ形
        self.assertEqual(got["試験花の国"], ["ツバキ"])                             # 立寒椿(カンツバキ)は写真が無い(カードなし)。「つばき園」の「つばき」はツバキ
        self.assertEqual(got["試験園"], [])                                         # 種の名前が無い: 代表の木を足さない
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_place_block_order_name_meta_text_photos(self):
        _r, html = self.make()
        sec = re.search(r'<section class="place">\s*<h3>試験野鳥公園</h3>(.*?)</section>', html, re.S).group(1)
        i_meta, i_text, i_photo = sec.index('class="place-meta"'), sec.index("40種の野鳥"), sec.index('<ul class="photos">')
        self.assertTrue(i_meta < i_text < i_photo)
        self.assertIn("横浜から直線で約22km", sec)

    def test_same_species_only_at_the_first_place(self):
        text = TEXT.replace("もみじやイチョウが見頃でした。", "もみじやイチョウが見頃で、池にはマガモもいました。")
        _r, html = self.make(text=text)
        got = places(html)
        self.assertIn("マガモ", got["試験野鳥公園"])
        self.assertEqual(got["試験寺"], ["イロハモミジ", "イチョウ"])
        self.assertEqual(html.count('aria-label="マガモ"'), 1)

    def test_aside_stays_at_the_end_of_the_section(self):
        _r, html = self.make()
        i_aside = html.index('<p class="aside">カモ類やハクチョウ')
        self.assertLess(html.rindex("</section>", 0, i_aside), i_aside)
        self.assertLess(i_aside, html.index("<h2>これから</h2>"))

    def test_aside_naming_one_place_goes_into_that_block(self):
        text = TEXT.replace("カモ類やハクチョウが見られるのは、冬鳥が初冬に北から渡ってきて、日本で冬を過ごすからです。",
                            "試験寺のもみじは、例年12月上旬まで楽しめます。")
        _r, html = self.make(text=text)
        sec = re.search(r'<section class="place">\s*<h3>試験寺</h3>(.*?)</section>', html, re.S).group(1)
        self.assertIn('<p class="aside">試験寺のもみじは', sec)
        self.assertEqual(html.count("試験寺のもみじは"), 1)


class NoUnrelatedSpecies(Base):
    """テスト 3・4: 本文に出ない種(名所の記録の花の種類のコスモス)・確かめられていない場所の種(冬桜)は載せない。"""

    def test_record_species_not_in_text_are_not_shown(self):
        r, html = self.make()
        self.assertNotIn("コスモス", html)
        self.assertNotIn("コスモス", [s["name"] for s in r["species"]])
        i_h2 = html.index("<h2>")
        self.assertNotIn('aria-label="ツバキ"', html[:i_h2])                       # 導入文の「ツバキ」の横に単独のカードを置かない
        self.assertEqual(html.count('aria-label="ツバキ"'), 1)                     # 「ツバキ」の出る場所(試験花の国)のブロックにだけ

    def test_unverified_place_species_are_not_candidates(self):
        r, html = self.make()
        plan = GAP.place_plan(self.save(), self.env, r["title"])
        self.assertNotIn("フユザクラ", plan["names"])
        self.assertNotIn("フユザクラ", html.split("<h2>注意</h2>")[0])
        self.assertNotIn('aria-label="フユザクラ"', html)

    def test_unverified_place_block_gets_no_photo(self):
        text = TEXT.replace("## これから\n\n", "## これから\n\n- **試験桜山公園**(直線で約100km) — 冬桜の名所です。\n")
        r, html = self.make(text=text)
        self.assertEqual(places(html)["試験桜山公園"], [])
        self.assertIn("試験桜山公園", r["omitted"]["unread_places"])


class Limits(Base):
    """テスト 5: 全体の上限(20)に当たっても、写真のある場所は最低 1 枚残る。場所ごとの上限は 8。"""

    def test_total_cap_keeps_one_per_place(self):
        P = GAP.place_cfg()
        self.assertEqual((GAP._limit(P["max_per_place"]), GAP._limit(P["max_total"]), GAP._limit(P["min_per_place"])), (8, 20, 1))
        birds = [f"試験鳥{k:02d}" for k in range(1, 30)]
        rows = []
        for j, (a, b) in enumerate(((0, 9), (9, 18), (18, 27), (27, 28))):
            rows.append(f"- **試験場所{j + 1}**(直線で約{j + 1}0km) — " + "・".join(birds[a:b]) + "がいます。")
        text = "導入の文です。\n\n## 今週末のおすすめ\n\n" + "\n".join(rows) + "\n\n出典\n・試験の会 https://example.org/a\n"
        r, html = self.make(text=text, cands={"birds": []})
        got = places(html)
        counts = [len(got[f"試験場所{j}"]) for j in range(1, 5)]
        self.assertEqual(sum(counts), 20)
        self.assertTrue(all(c >= 1 for c in counts), counts)
        self.assertTrue(all(c <= 8 for c in counts), counts)
        self.assertEqual(counts[3], 1)
        self.assertEqual(len(r["omitted"]["over_limit"]), 28 - 20)
        self.assertEqual(got["試験場所1"], birds[: counts[0]])                    # 減らすのは各場所の後ろから(文の順を保つ)

    def test_embed_budget_still_keeps_the_first_photo_of_each_place(self):
        plan = {"items": {"2:0": {"name": "試験場所1", "meta": "1km", "body": "試験鳥01・試験鳥02・試験鳥03", "species": [{"name": n} for n in ("試験鳥01", "試験鳥02", "試験鳥03")]},
                          "2:1": {"name": "試験場所2", "meta": "2km", "body": "試験鳥04", "species": [{"name": "試験鳥04"}]}},
                "into": {}, "aside": [], "rename": {}, "named": ["試験鳥01", "試験鳥02", "試験鳥03", "試験鳥04"]}
        text = "導入。\n\n## 場所\n\n- **試験場所1**(1km) — 試験鳥01・試験鳥02・試験鳥03\n- **試験場所2**(2km) — 試験鳥04\n"
        photos = {n: ({"image_type": "jpeg"}, n.encode("utf-8") * 30) for n in ("試験鳥01", "試験鳥02", "試験鳥03", "試験鳥04")}
        doc = {"route": "guide", "text": text, "species": [], "markdown": True, "title": "題", "places_plan": plan}
        size = (len(photos["試験鳥01"][1]) + 2) // 3 * 4
        html, _l, shown = APG.build(doc, photo_for=photos.get, photo_credit=lambda m: "撮影 A", csp="default-src 'none'", max_bytes=size * 2)
        got = places(html)
        self.assertEqual(got["試験場所1"], ["試験鳥01"])
        self.assertEqual(got["試験場所2"], ["試験鳥04"])
        self.assertEqual(doc["_omitted"]["over_limit"], ["試験鳥02", "試験鳥03"])


class WorkNotesOffThePage(Base):
    """テスト 7: 「上限のため」「写真が取れなかった」の文はページに出さず、作業の記録(ask page の標準エラー・logs/last_guide_page.json)へ。"""

    def test_notes_are_in_the_record_not_on_the_page(self):
        r, html = self.make()
        self.assertNotIn("上限のため", html)
        self.assertNotIn("写真が取れなかった", html)
        self.assertEqual(r["omitted"]["no_photo"], ["カンツバキ"])
        self.assertIn("写真が取れなかった種: カンツバキ", r["notes"])
        rec = json.loads(GAP.last_page_path(self.env).read_text(encoding="utf-8"))
        self.assertEqual(rec["omitted"]["no_photo"], ["カンツバキ"])

    def test_cli_prints_title_and_notes_to_stderr(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        from ikimonobiyori import ask
        self.save()
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict("os.environ", self.env), mock.patch.object(ask, "_clock", return_value=NOW), \
                mock.patch.object(GAP, "ensure_photos", return_value={"ran": False, "requests": 0, "results": {}}), \
                redirect_stdout(out), redirect_stderr(err):
            code = ask.main(["page"])
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("題: 今週のおすすめ(12/12・12/13)", err.getvalue())
        self.assertIn("写真が取れなかった種: カンツバキ", err.getvalue())
        self.assertNotIn("写真が取れなかった", out.getvalue())


class TitleAndHeadings(Base):
    """テスト 8: <title> と <h1> は同じ(日付つき)。h1 と同じ意味の h2 は別の言葉。Artifact の題が違えば公開の前に止める。"""

    def test_title_equals_h1_and_has_dates(self):
        r, html = self.make()
        t = re.search(r"<title>(.*?)</title>", html).group(1)
        self.assertEqual(t, re.search(r"<h1>(.*?)</h1>", html).group(1))
        self.assertEqual(t, "今週のおすすめ(12/12・12/13)")
        self.assertEqual(r["title"], t)
        self.assertNotIn("<h2>今週末のおすすめ</h2>", html)
        self.assertIn("<h2>" + GAP.place_cfg()["same_heading"] + "</h2>", html)

    def test_weekend_question_keeps_its_word(self):
        r, _html = self.make(question="今週末のおすすめを教えて、artifactにして")
        self.assertEqual(r["title"], "今週末のおすすめ(12/12・12/13)")

    def test_hook_stops_a_different_artifact_title(self):
        r, html = self.make()
        f = Path(r["path"])
        ok = {"tool_name": "mcp__claude-artifacts__publish_files", "tool_input": {"title": r["title"], "files": [{"as": "index.html", "path": str(f)}]}}
        self.assertEqual(HOOK.decide(ok, self.env), (False, None))
        bad = {"tool_name": "mcp__claude-artifacts__publish_files", "tool_input": {"title": "今週末のおすすめ(12/12・12/13)", "files": [{"as": "index.html", "path": str(f)}]}}
        stop, why = HOOK.decide(bad, self.env)
        self.assertTrue(stop)
        self.assertIn(r["title"], why)

    def test_hand_edit_with_new_part_names_is_stopped(self):
        stop, _why = HOOK.decide({"tool_name": "mcp__claude-artifacts__edit_version",
                                  "tool_input": {"edits": [{"old_text": '<section class="place">', "new_text": ""}]}}, self.env)
        self.assertTrue(stop)


class CheckBeforePublishing(Base):
    """公開の前の確かめ: 写真を別の場所のブロックに動かしたページは外れる。"""

    def test_photo_moved_to_another_place_is_caught(self):
        r, html = self.make()
        card = re.search(r'<li class="photo"><div class="ph ph\d+" role="img" aria-label="イチョウ">.*?</li>', html, re.S).group(0)
        moved = html.replace(card, "").replace('<h3>試験園</h3>', '<h3>試験園</h3><ul class="photos">' + card + "</ul>", 1)
        info = {"sections": False, "places": True, "words": {"イチョウ": ["イチョウ"]}, "derived": {}, "allowed_urls": None, "centers": {}}
        self.assertIn("photo_outside", [e["code"] for e in GAP.check_page(moved, info)["errors"]])


class NeutralPartNames(Base):
    """部品の名前は種類に依らない(photos・photo)。鳥だけのページも同じ CSS。"""

    def test_cards_use_neutral_names(self):
        _r, html = self.make()
        self.assertIn('<ul class="photos"><li class="photo">', html)
        self.assertNotIn('class="bird"', html)
        self.assertNotIn('class="birds"', html)
        from ikimonobiyori.park_page import CSS
        self.assertIn(".photos {", CSS)
        self.assertNotIn(".birds {", CSS)


class PlacesBeforeAnyHeading(Base):
    """見出し(##)の前に場所の箇条がある答えも、場所のブロックにする(手元の答えの多くがこの形)。"""

    def test_places_without_headings(self):
        text = ("今週末は、試験寺のもみじが見頃です。\n\n"
                "- **試験寺**(直線で約18km) — 12月3日時点では、もみじやイチョウが見頃でした。\n"
                "- **試験野鳥公園**(直線で約22km) — マガモとカワセミが見られます。\n\n"
                "出典\n・試験の会 https://example.org/a\n")
        r, html = self.make(text=text)
        got = places(html)
        self.assertEqual(got, {"試験寺": ["イロハモミジ", "イチョウ"], "試験野鳥公園": ["マガモ", "カワセミ"]})
        self.assertLess(html.index('<p class="lead">今週末は'), html.index('<section class="place">'))
        self.assertEqual(len(re.findall(r'class="ph ph\d+"', html)), 4)          # 埋め込んだ写真は、どれもカードに出ている
        self.assertTrue(r["check"]["ok"], r["check"])


class NoSpeciesAtAnyPlace(Base):
    """どの場所の文・名前にも種が出ない答え(導入文だけに「河津桜」)は、今までの形(写真が 0 枚にならない)。"""

    def test_falls_back_to_the_previous_layout(self):
        text = ("試験川の河津桜が見どころです。\n\n- **試験川**(直線で約30km) — 例年2月上旬〜3月上旬です。\n"
                "- **試験の丘**(直線で約40km) — 例年2月中旬からです。\n\n出典\n・試験町 https://example.org/a\n")
        doc = self.save(text=text)
        self.assertIsNone(GAP.place_plan(doc, self.env, "題"))
        r, html = self.make(text=text)
        self.assertNotIn('<section class="place">', html)
        self.assertNotIn("写真が取れなかった", html)


class NotPlaceItems(Base):
    """場所の箇条が無い答え(知識の答えなど)は今までどおり(場所のブロックにしない)。"""

    def test_no_place_items_no_plan(self):
        text = "はじめの文。\n\n## 谷\n谷ではイチョウが見られます。\n\n- **見分け方**: 葉の形で見分けます。\n"
        self.assertIsNone(GAP.place_plan({"text": text, "brief": BID}, self.env))


if __name__ == "__main__":
    unittest.main()
