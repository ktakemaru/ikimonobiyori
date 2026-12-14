"""段階29 フェーズB: 野鳥の案内の HTML ページ。文は guide find --text と同じ・安全(エスケープ・CSP・data URI・リンク)。通信なし。"""
import html
import io
import os
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide, guide_page
from test_stage23 import item, recs, build
from test_stage29 import JPEG, PNG

P = guide.load_policy()
NOW = datetime(2026, 10, 31, 9, 0, tzinfo=timezone(timedelta(hours=9)))
U1, U2, U3 = "https://rurubu.jp/andmore/spot/1", "https://www.walkerplus.com/article/1/", "https://www.city.example.lg.jp/kanko/a.html"
WINTER = {"text": "11月〜2月", "from": "11月", "to": "2月末"}
EVIL = '<script>alert("x")</script>'
KINDS = {U1: {"kinds": ["カワセミ", "ヤマセミ"]}, U2: {"kinds": ["カワセミ"]}}
META = {"name": "カワセミ", "image_type": "jpeg", "license": "CC BY", "attribution": "(c) 撮影者, some rights reserved (CC BY)",
        "photo_page": "https://www.inaturalist.org/photos/111"}


class TextNodes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text, self.tags = [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        if data.strip():
            self.text.append(data)


def parse(page):
    p = TextNodes()
    p.feed(page)
    return p


def line_facts(line, policy):
    """find --text の 1 行(「名前(所在) — 本文」)から、項目ごとの事実を取り出す: 時期・種類・出どころの区分・出発地・距離・範囲の端・参照数。
    本文の形は answer_parts の bits(例年の時期 → 種類 → 定評などの段階 → 出どころの区分 → 距離)+ 文末の参照数。"""
    body = line.split(" — ", 1)[1] if " — " in line else line.split("(", 1)[-1]
    a = policy["answer"]["bits"]
    labels = "|".join(re.escape(x) for x in policy["tiers"]["labels"].values())
    suffix = re.escape(policy["reference_count"]["suffix"]).replace(r"\{n\}", r"(?P<n>\d+)")
    pat = (rf"^(?:{re.escape(a['season'].split('{')[0])}(?P<season>.+?)、(?=種類: |(?:{labels})、{re.escape(a['classes'].split('{')[0])}))?"
           rf"(?:{re.escape(a['kinds'].split('{')[0])}(?P<kinds>.+?)、(?=(?:{labels})、))?"
           rf"(?:{labels})、{re.escape(a['classes'].split('{')[0])}(?P<classes>.+?)"
           rf"(?:、(?P<origin>[^、]+?)から約(?P<km>\d+) km(?P<edge>、{re.escape(a['edge'])})?)?{suffix}$")
    m = re.match(pat, body)
    if not m:
        return None
    g = m.groupdict()
    return {"season": g["season"], "kinds": g["kinds"].split("・") if g["kinds"] else [], "classes": g["classes"], "origin": g["origin"],
            "km": g["km"], "edge": bool(g["edge"]), "n": g["n"]}


def page_cards(page, parts):
    """ページのカード(欄ごと・出てくる順)を、answer_parts の行と同じ並びで返す → [(欄の見出し, 行, カードの HTML)]。見出し・題名・数が合わなければ AssertionError。"""
    hp = P["photos"]["html"]["headings"]["places"]
    out = []
    for sec in parts["sections"]:
        heading = hp if sec["key"] == "recommend" else sec["heading"]
        m = re.search(rf"<h2>{re.escape(html.escape(heading))}</h2>(.*?)(?=<h2>|$)", page, flags=re.S)
        if not sec["rows"]:
            continue
        assert m, f"欄がない: {heading}"
        cards = [c for c in re.split(r'<li class="card">', m.group(1))[1:]]
        assert len(cards) == len(sec["rows"]), (heading, len(cards), len(sec["rows"]))
        for row, card in zip(sec["rows"], cards):
            title = f'{row["index"]}. {row["name"]}' if row["index"] else row["name"]
            assert card.startswith(f"<h3>{html.escape(title)}</h3>"), (title, card[:80])
            out.append((heading, row, card))
    return out


def card_facts(card, policy):
    """カードの HTML から、画面に出る項目ごとの事実を取り出す(line_facts と同じ形)。"""
    h, a = policy["photos"]["html"], policy["answer"]["bits"]
    facts = re.search(r'<ul class="facts">(.*?)</ul>', card, flags=re.S)
    items = [html.unescape(x) for x in re.findall(r"<li>(.*?)</li>", facts.group(1))] if facts else []
    out = {"season": None, "kinds": [], "classes": None, "origin": None, "km": None, "edge": False, "n": None}
    pre_season, pre_kinds = a["season"].split("{")[0], h["row_birds"].split("{")[0]
    for it in items:
        if it.startswith(pre_season):
            out["season"] = it[len(pre_season):]
        elif it.startswith(pre_kinds):
            out["kinds"] = it[len(pre_kinds):].split("・")
        else:
            m = re.match(r"^(?:(?P<origin>.+?)から約(?P<km>\d+) km(?P<edge>" + re.escape(h["row_edge"]) + r")?・)?参照数 (?P<n>\d+)$", it)
            if m:
                out.update(origin=m.group("origin"), km=m.group("km"), edge=bool(m.group("edge")), n=m.group("n"))
    pre_classes = a["classes"].split("{")[0]
    m = re.search(r'<p class="faint">(.*?)</p>', card, flags=re.S)
    if m and html.unescape(m.group(1)).startswith(pre_classes):
        out["classes"] = html.unescape(m.group(1))[len(pre_classes):]
    return out


def fact_mismatches(page, parts, policy):
    """ページの各カードの項目(時期・種類・出どころの区分・距離・参照数)が、find --text の同じ場所の 1 行の内容と食い違うところの一覧(空 = 合格)。
    欠けている項目・余分な項目・数や名前の違いのどれも食い違いとして数える。"""
    bad = []
    for heading, row, card in page_cards(page, parts):
        want = line_facts(row["line"], policy)
        if want is None:
            bad.append((row["name"], "find --text の行を読めない"))
            continue
        got = card_facts(card, policy)
        for k in want:
            if want[k] != got[k]:
                bad.append((row["name"], k, want[k], got[k]))
    return bad


def entries(*specs, theme="野鳥"):
    """specs: (名前, [url...], {url: 追加の項目})"""
    rows = []
    for name, urls, extra in specs:
        rows += recs(*[item(u, name=name, theme=theme, **(extra.get(u) or {})) for u in urls])
    return list(build(rows).values())


def parts_for(es, on=date(2026, 10, 30), themes=("野鳥",)):
    found = guide.find(es, themes=set(themes), on=on, policy=P, origin="横浜")       # 2026-12-14: 既定が東京になったので、出発地の行に合わせて横浜を明示
    return found, guide.answer_parts(found, P, origin_line="出発地: 横浜", themes=set(themes))


def page_for(parts, found=None, photos=None, retired=frozenset()):
    return guide_page.build_page(parts, policy=P, now=NOW, kind_notes=(found or {}).get("kind_notes") or [],
                                 photo_for=lambda n: (photos or {}).get(n), retired_urls=retired)


class SameSentences(unittest.TestCase):
    def test_every_row_is_in_the_page_exactly_as_find_text_says(self):
        found = guide.find(guide.build()[0], themes={"野鳥", "冬鳥"}, on=date(2026, 10, 30), policy=P)
        parts = guide.answer_parts(found, P, origin_line="出発地: 横浜", themes={"野鳥", "冬鳥"})
        text = guide.render_answer(found, P, origin_line="出発地: 横浜", themes={"野鳥", "冬鳥"})
        nodes = parse(page_for(parts, found)).text
        rows = [r for sec in parts["sections"] for r in sec["rows"]]
        self.assertGreater(len(rows), 20)
        # 項目ごとの事実(時期・種類・距離・参照数・出どころの区分)が、find --text の同じ場所の 1 行の内容と食い違わない(段階31 の続き。ユーザー承認 2026-10-31)。
        # 欠けた項目・余分な項目・数や名前の違いは食い違いになる(反例は test_stage31.FactCheckCatchesMistakes)
        self.assertEqual(fact_mismatches(page_for(parts, found), parts, P), [])
        self.assertEqual(len(page_cards(page_for(parts, found), parts)), len(rows))        # 全部の行がカードになっている
        for r in rows:
            self.assertIn(r["line"] + "\n", text)                                    # 文字の答えの 1 行そのもの
            self.assertIsNotNone(line_facts(r["line"], P), r["line"])                # どの行も項目に分けて読める(読めない行を見逃さない)
            self.assertIn(r["where"], nodes)
            head = f"{r['index']}. {r['name']}" if r["index"] else r["name"]
            self.assertIn(head, nodes)
            self.assertEqual(r["line"].split(" — ", 1)[1], r["body"])
        for w in (parts["origin_line"], parts["legend"], *parts["notes"]):
            self.assertIn(w, nodes)
        self.assertEqual(sum(1 for t in nodes if t == parts["legend"]), 1)           # 凡例は 1 回

    def test_sections_of_find_all_appear_with_their_headings(self):
        es = entries(("試験の沼", [U1, U2], KINDS), ("一件の池", [U1], {}))
        found, parts = parts_for(es, on=date(2026, 5, 1))
        nodes = parse(page_for(parts, found)).text
        self.assertIn(P["answer"]["headings"]["reference"], nodes)
        self.assertIn("一件の池", nodes)

    def test_unknown_season_and_out_of_range_sections_appear(self):
        es = entries(("冬鳥の池", [U1, U2], {}), theme="冬鳥")
        found = guide.find(es, themes={"冬鳥"}, on=date(2026, 10, 30), policy=P)
        far = {**es[0], "name": "遠い池", "range": {**es[0]["range"], "status": "out_of_range", "km": 300}}
        found["out_of_range"] = [far]
        parts = guide.answer_parts(found, P, origin_line="出発地: 横浜", themes={"冬鳥"}, show_out_of_range=True)
        nodes = parse(page_for(parts, found)).text
        self.assertIn(P["answer"]["headings"]["no_season"], nodes)
        self.assertIn(P["answer"]["headings"]["out_of_range"], nodes)
        self.assertIn("遠い池", nodes)

    def test_numbers_in_the_page_come_from_the_answer(self):
        found = guide.find(guide.build()[0], themes={"野鳥", "冬鳥"}, on=date(2026, 10, 30), policy=P)
        parts = guide.answer_parts(found, P, origin_line="出発地: 横浜", themes={"野鳥", "冬鳥"})
        answer = guide.render_answer(found, P, origin_line="出発地: 横浜", themes={"野鳥", "冬鳥"})
        for n in re.findall(r"約\d+ km|参照数 \d+", " ".join(parse(page_for(parts, found)).text)):
            self.assertIn(n, answer)


class Photos(unittest.TestCase):
    def setUp(self):
        self.es = entries(("試験の沼", [U1, U2], KINDS))
        self.found, self.parts = parts_for(self.es)

    def test_species_without_photo_is_a_names_only_line_and_never_borrows_another_image(self):
        # 段階39 A-7: 写真がない種は「写真なし」の枠にせず、名前だけの行（イラストにもしない）
        om = []
        page = guide_page.build_page(self.parts, policy=P, now=NOW, kind_notes=(self.found or {}).get("kind_notes") or [], photo_for=lambda n: None, omitted=om)
        # 2026-12-12 続き(指示書 page-layout-followup §5。本人の決定): 写真が取れなかった種の行はページに出さず、作業の記録(omitted)へ
        self.assertNotIn(P["photos"]["html"]["no_photo_names"].split("{")[0], " ".join(parse(page).text))
        self.assertIn("カワセミ", om)
        self.assertEqual([t for t in parse(page).tags if t[0] in ("img", "svg")], [])
        self.assertNotIn('class="ph ph', page)
        self.assertIn("カワセミ", " ".join(parse(page).text))

    def test_photo_is_embedded_as_data_uri_with_credit_and_license_and_link(self):
        page = page_for(self.parts, self.found, photos={"カワセミ": (META, JPEG)})
        self.assertEqual([a for t, a in parse(page).tags if t == "img"], [])                       # 段階39 A-6: 写真は CSS に 1 回だけ（data: URI）。カードはクラスで参照する
        self.assertIn('background-image: url("data:image/jpeg;base64,', page)
        self.assertTrue([a for t, a in parse(page).tags if t == "div" and "ph" in (a.get("class") or "").split()])
        text = " ".join(parse(page).text)
        self.assertIn("(c) 撮影者, some rights reserved (CC BY)", text)
        self.assertIn("CC BY", text)
        self.assertIn(P["photos"]["html"]["photo_note"], text)
        self.assertIn(P["photos"]["html"]["credit"], text)
        hrefs = [a["href"] for t, a in parse(page).tags if t == "a"]
        self.assertIn("https://www.inaturalist.org/photos/111", hrefs)

    def test_only_species_that_have_photos_get_credits(self):
        page = page_for(self.parts, self.found, photos={"カワセミ": (META, JPEG)})
        self.assertEqual(len([t for t in parse(page).text if t.startswith("カワセミ: 撮影者")]), 1)
        self.assertFalse([t for t in parse(page).text if t.startswith("ヤマセミ: 撮影者")])

    def test_png_uses_its_mime_type(self):
        page = page_for(self.parts, self.found, photos={"カワセミ": ({**META, "image_type": "png"}, PNG)})
        self.assertIn("data:image/png;base64,", page)


class Safety(unittest.TestCase):
    def evil_page(self):
        es = entries((EVIL, [U1, U2], {U1: {"kinds": [EVIL, "カワセミ"]}, U2: {"kinds": [EVIL, "カワセミ"]}}))
        for e in es:
            e["sources"] = [{"url": "javascript:alert(1)", "publisher": EVIL, "host": "x"},
                            {"url": 'https://ok.example.org/a"onmouseover="x', "publisher": "p", "host": "ok.example.org"},
                            {"url": "https://ok.example.org/fine", "publisher": "<img src=x onerror=alert(1)>", "host": "ok.example.org"},
                            {"url": "data:text/html,<script>1</script>", "publisher": "d", "host": "d"}]
        found, parts = parts_for(es)
        meta = {**META, "attribution": EVIL, "photo_page": "javascript:alert(2)"}
        return page_for(parts, found, photos={"カワセミ": (meta, JPEG)})

    def test_script_in_data_is_shown_as_text_not_run(self):
        page = self.evil_page()
        self.assertNotIn("<script", page.lower())
        self.assertNotIn("<img src=x", page.lower())
        self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;", page)
        self.assertIn(EVIL, " ".join(parse(page).text))                               # 文字として表示される
        self.assertFalse([t for t, a in parse(page).tags if t == "script"])
        for t, a in parse(page).tags:
            self.assertFalse([k for k in a if k.startswith("on")], (t, a))

    def test_no_javascript_and_csp_meta_present(self):
        page = self.evil_page()
        metas = [a for t, a in parse(page).tags if t == "meta" and a.get("http-equiv") == "Content-Security-Policy"]
        self.assertEqual([m["content"] for m in metas], ["default-src 'none'; img-src data:; style-src 'unsafe-inline'"])

    def test_images_are_only_data_uris(self):
        page = self.evil_page()
        self.assertEqual([a for t, a in parse(page).tags if t == "img"], [])
        urls = re.findall(r"url\(([^)]*)\)", page)
        self.assertTrue(urls)
        self.assertTrue(all(u.startswith('"data:image/') for u in urls), urls)                   # 段階39: 画像の URL は data: だけ（外部の URL を書かない）
        self.assertNotRegex(page, r"https?://[^\s\"']*\.(jpe?g|png|webp)")

    def test_links_are_http_https_only_with_noopener(self):
        page = self.evil_page()
        links = [a for t, a in parse(page).tags if t == "a"]
        self.assertTrue(links)
        for a in links:
            self.assertRegex(a["href"], r"^https?://")
            self.assertEqual(a["rel"], "noopener noreferrer")
        self.assertNotIn("javascript:", page)
        self.assertNotIn('onmouseover="x', page)

    def test_retired_source_links_are_not_shown(self):
        es = entries(("試験の沼", [U1, U2, U3], KINDS))
        found, parts = parts_for(es)
        hrefs = [a["href"] for t, a in parse(page_for(parts, found, retired={U1})).tags if t == "a"]
        self.assertNotIn(U1, hrefs)
        self.assertIn(U2, hrefs)
        self.assertIn(U3, hrefs)

    def test_mobile_and_print_css_and_text_badges(self):
        found, parts = parts_for(entries(("試験の沼", [U1, U2], KINDS)))
        page = page_for(parts, found)
        self.assertIn("@media (max-width", page)
        self.assertIn("@media print", page)
        self.assertIn('name="viewport"', page)
        self.assertIn(P["answer"]["headings"]["recommend"], parse(page).text)          # 時期のバッジは文字でも示す(色だけに頼らない)


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)

    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = guide.main(argv)
        return rc, out.getvalue().strip(), err.getvalue()

    def test_writes_under_the_data_dir_and_prints_the_absolute_path_on_one_line(self):
        rc, out, _ = self.run_main(["page", "--theme", "野鳥", "--from", "横浜", "--date", "2026-10-30"])
        self.assertEqual(rc, 0)
        p = Path(out)
        self.assertTrue(p.is_absolute() and p.is_file())
        self.assertEqual(len(out.splitlines()), 1)
        self.assertIn(Path(self.tmp.name).resolve(), p.resolve().parents)
        page = p.read_text(encoding="utf-8")
        self.assertIn("<title>野鳥の案内</title>", page)
        self.assertIn("出発地: 横浜", page)

    def test_the_page_has_the_same_places_as_find_text(self):
        _, out, _ = self.run_main(["page", "--date", "2026-10-30"])
        names = {html.unescape(n) for n in re.findall(r"<h3>(?:\d+\. )?(.+?)</h3>", Path(out).read_text(encoding="utf-8"))}
        found = guide.find(guide.build()[0], themes={"野鳥", "冬鳥"}, on=date(2026, 10, 30), policy=P)
        expected = {r["name"] for sec in guide.answer_parts(found, P)["sections"] for r in sec["rows"]}
        self.assertTrue(expected <= names)

    def test_from_tokyo_changes_the_origin_line(self):
        _, out, _ = self.run_main(["page", "--from", "東京", "--date", "2026-10-30"])
        self.assertIn("出発地: 東京", Path(out).read_text(encoding="utf-8"))

    def test_refuses_to_write_into_the_repository(self):
        target = H.ROOT / "docs" / "oops.html"
        rc, _, _ = self.run_main(["page", "--out", str(target)])
        self.assertEqual(rc, 2)
        self.assertFalse(target.exists())

    def test_allows_a_path_outside_the_repository(self):
        with tempfile.TemporaryDirectory() as d2:
            rc, _, _ = self.run_main(["page", "--out", str(Path(d2) / "x" / "a.html")])
            self.assertEqual(rc, 0)
            self.assertTrue((Path(d2) / "x" / "a.html").is_file())

    def test_unknown_word_is_not_guessed(self):
        rc, _, _ = self.run_main(["page", "--theme", "ありえない言葉"])
        self.assertEqual(rc, 1)

    def test_page_command_makes_no_requests(self):
        with mock.patch("socket.socket", side_effect=AssertionError("通信しない")):
            rc, _, _ = self.run_main(["page", "--date", "2026-10-30"])
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
