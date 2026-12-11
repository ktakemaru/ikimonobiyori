"""写真つきページ: 「白鳥」「ハクチョウ」に写真が付く(2026-12-11。合成データ。通信しない)。

漢字の「白鳥」はページの書き方の表(guide_page.aliases)に無く、総称の「ハクチョウ」は代表の種(page.representatives)が
決まっていなかったので、文から種として拾われず、写真が付かなかった。「白鳥」を「ハクチョウ」と同じに読み、代表をコハクチョウにする
(仮置き。自分のカタログ wintering_birds.yaml の越冬地 5 か所すべてに書いてある種)。種の名前が書いてあれば、その種の写真。
"""
import tempfile
import unittest
from pathlib import Path

import helpers as H  # noqa: F401  (通信禁止)
import yaml

from ikimonobiyori import answer_page as APG
from ikimonobiyori import guide_answer_page as GAP

ROOT = Path(__file__).resolve().parent.parent


def names(text):
    with tempfile.TemporaryDirectory() as tmp:
        return [n for n, _ in GAP.species_all({"brief": "b-none", "text": text}, {"IKIMONOBIYORI_DATA_DIR": tmp})]


class Swans(unittest.TestCase):
    def test_kanji_and_katakana_are_the_generic_swan(self):
        self.assertEqual(names("多々良沼で白鳥が見られます。"), ["ハクチョウ"])
        self.assertEqual(names("本埜白鳥の郷では、ハクチョウが見られます。"), ["ハクチョウ"])

    def test_named_species_keep_their_own_photo(self):
        self.assertEqual(names("コハクチョウとオオハクチョウが来ます。"), ["コハクチョウ", "オオハクチョウ"])
        self.assertEqual(names("大白鳥と小白鳥が来ます。"), ["オオハクチョウ", "コハクチョウ"])

    def test_theme_is_birds(self):
        with tempfile.TemporaryDirectory() as tmp:
            got = GAP.species_all({"brief": "b-none", "text": "白鳥が来ています。"}, {"IKIMONOBIYORI_DATA_DIR": tmp})
        self.assertEqual(got, [("ハクチョウ", "野鳥")])

    def test_representative_is_kohakucho_and_the_caption_says_so(self):
        r = APG.representative("ハクチョウ")
        self.assertEqual((r["name"], r["label"]), ("コハクチョウ", "コハクチョウ"))
        self.assertTrue(r["reason"])
        meta = {"image_type": "jpeg", "license": "CC BY", "attribution": "撮影者1", "photo_page": "https://www.inaturalist.org/photos/1",
                "source": None, "state": "", "scientific": "Cygnus columbianus", "rule": 1}
        photos = {"コハクチョウ": (meta, b"\xff\xd8\xff" + b"\x01" * 100)}
        doc = {"route": "guide", "question": "試験?", "text": "白鳥が来ています。", "species": ["ハクチョウ"]}
        html, _l, shown = APG.build(doc, photo_for=photos.get, photo_credit=lambda m: f"写真: {m['attribution']}・{m['license']}",
                                    csp="default-src 'none'", max_bytes=None)
        self.assertEqual(shown, [("ハクチョウ", True)])
        self.assertIn(APG.cfg()["representative_caption"].format(label="コハクチョウ"), html)   # 「写真はコハクチョウ」

    def test_kohakucho_is_in_every_wintering_site_of_the_catalog(self):
        cat = yaml.safe_load((ROOT / "ikimonobiyori" / "data" / "catalog" / "wintering_birds.yaml").read_text(encoding="utf-8"))
        live = [e for e in cat["entries"] if e.get("status") == "approved"]
        self.assertTrue(live)
        for e in live:                                                   # 代表に選んだ理由(越冬地のすべてに書いてある種)
            self.assertIn("コハクチョウ", e["species"], e["name"])


if __name__ == "__main__":
    unittest.main()
