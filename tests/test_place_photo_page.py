"""2026-12-17 本人の決定: 写真つきページの場所のブロックに、場所の代表写真(大きく 1 枚)と種の丸いアイコン。合成データ。通信しない。"""
import re
import unittest
from pathlib import Path
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)
from test_page_place_layout import NOW, TABLE, TEXT, Base
from test_place_photos import row

from ikimonobiyori import guide_answer_page as GAP
from ikimonobiyori import place_photos as PP

TWICE = TEXT.replace("見頃でした。\n- **試験寺**", "見頃でした。カワセミもいます。\n- **試験寺**")


class Page(Base):
    rows = [row("bird", "試験野鳥公園"), row("en", "試験園"), row("tera", "試験寺", "candidate")]

    def setUp(self):
        super().setUp()
        self.repo = Path(self.tmp.name) / "repo"
        for s in ("bird", "en", "tera"):
            p = PP.cache_dir(self.env) / f"{s}_640.jpg"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"\xff\xd8\xff" + s.encode() * 30)
        m = mock.patch.object(PP, "rows", lambda path=None: self.rows)
        m.start()
        self.addCleanup(m.stop)

    def html(self, candidates=False, **kw):
        r = GAP.make(self.save(**kw), NOW, self.env, fetch=False, candidates=candidates)
        return r, Path(r["path"]).read_text(encoding="utf-8")

    def block(self, html, name):
        return next(m.group(0) for m in re.finditer(r'<section class="place">.*?</section>', html, re.S) if f"<h3>{name}</h3>" in m.group(0))

    def test_order_in_the_block(self):
        r, h = self.html()
        b = self.block(h, "試験野鳥公園")
        self.assertTrue(b.index("40種の野鳥") < b.index('<figure class="place-photo">') < b.index('<div class="icons">'))
        self.assertIn('aria-label="試験野鳥公園の写真"', b)
        self.assertIn("<h3>カワセミ</h3>", b)
        self.assertNotIn("credit", b)                                   # 作者・ライセンスは出典の欄
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_credits_after_the_sources(self):
        _r, h = self.html()
        c = h[h.index('<section class="photo-credits">'):]
        self.assertGreater(h.index('<section class="photo-credits">'), h.index("試験の会"))
        self.assertIn("試験野鳥公園: 作者bird(CC BY 4.0)", c)
        self.assertIn('href="https://commons.wikimedia.org/wiki/File:bird.jpg"', c)
        self.assertIn("カワセミ: ", c)

    def test_places_without_a_photo_keep_the_old_block(self):
        _r, h = self.html()
        with mock.patch.object(PP, "rows", lambda path=None: []):
            _r, old = self.html()
        same = [re.sub(r"ph\d+", "ph", self.block(x, "試験花の国")) for x in (h, old)]      # 画像の通し番号のほかは同じ
        self.assertEqual(*same)
        self.assertNotIn("place-photo", self.block(h, "試験寺"))         # 候補は出さない

    def test_no_approved_photo_gives_the_same_page_as_before(self):
        with mock.patch.object(PP, "rows", lambda path=None: []):
            _r, old = self.html(text=TWICE)
        with mock.patch.object(PP, "rows", lambda path=None: [row("bird", "試験野鳥公園", "candidate"), row("none", "試験園")]):      # 候補だけ・読めない写真
            _r, new = self.html(text=TWICE)
        self.assertEqual(old, new)
        for w in ("place-photo", "icons", "photo-credits", "丸い写真"):
            self.assertNotIn(w, new)

    def test_candidates_only_with_the_flag_and_marked(self):
        last = GAP.last_page_path(self.env)
        self.html()
        kept = last.read_text(encoding="utf-8")
        r, h = self.html(candidates=True)
        self.assertIn("<figcaption>[仮] 未承認の写真</figcaption>", self.block(h, "試験寺"))
        self.assertEqual(h.count("未承認の写真"), 1)
        self.assertTrue(Path(r["path"]).name.startswith("sample_"))
        self.assertEqual(last.read_text(encoding="utf-8"), kept)        # 公開するページの記録は変えない

    def test_same_species_is_embedded_once_and_reused(self):
        r, h = self.html(text=TWICE)
        self.assertIn('aria-label="カワセミ"', self.block(h, "試験野鳥公園"))
        self.assertIn('aria-label="カワセミ"', self.block(h, "試験園"))
        self.assertEqual(len(set(re.findall(r'class="ph (ph\d+)" role="img" aria-label="カワセミ"', h))), 1)
        self.assertLess(h.count("data:image/"), 100)
        self.assertTrue(r["check"]["ok"], r["check"])

    def test_small_icon_is_used_when_it_exists(self):
        with mock.patch.object(PP, "species_icon", lambda tid, env=None, root=None: ({"image_type": "jpeg"}, b"\xff\xd8\xffSMALL" + bytes([tid]))):
            _r, h = self.html()
        import base64
        want = base64.b64encode(b"\xff\xd8\xffSMALL" + bytes([TABLE["カワセミ"]["taxon_id"]])).decode()
        self.assertIn(want, h)

    def test_places_page_even_when_no_species_is_named(self):
        text = "今週末は、公園の散歩がおすすめです。\n\n## 今週末のおすすめ\n\n- **試験園** — 12月3日時点では、園内を歩けます。\n\n出典\n・試験の会 https://example.org/a\n"
        r, h = self.html(text=text)
        self.assertIn('aria-label="試験園の写真"', h)
        self.assertEqual(r["photos"], 0)
        with mock.patch.object(PP, "rows", lambda path=None: []):
            _r, old = self.html(text=text)
        self.assertNotIn('<section class="place">', old)


del Base

if __name__ == "__main__":
    unittest.main()
