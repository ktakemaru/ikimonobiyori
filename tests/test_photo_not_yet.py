"""咲く前の場所の花の写真(2026-12-11)。写真は咲いた姿なので、説明の先頭に「写真は咲いたときの姿です。」を足す(写真は外さない)。

合成データ(資料の facts.json と写真のキャッシュを一時フォルダに作る)。通信しない。
"""
import json
import struct
import tempfile
import unittest
from datetime import datetime

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_answer_page as GAP
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_photos

NOTE = GAP.cfg()["not_yet"]["note"]
BID = "b20261211-test0001"


def jpeg(w=800, h=600):
    return b"\xff\xd8" + b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\x01\x11\x00" + b"\x00" * 50


class NotYet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}

    def tearDown(self):
        self.tmp.cleanup()

    def facts(self, cands):
        w = GB.brief_dir(self.env) / f"{BID}.work"
        w.mkdir(parents=True, exist_ok=True)
        (w / "facts.json").write_text(json.dumps({"subjects": {"flowers": {"candidates": cands}}}, ensure_ascii=False), encoding="utf-8")

    def cand(self, name, state, kind="ウメ"):
        return {"name": name, "flower_kinds": [kind], "current": {"state": state} if state else {}}

    def names(self, text):
        return GAP.not_yet_species({"brief": BID, "text": text}, self.env)

    def test_only_buds_get_the_note(self):
        self.facts([self.cand("試験梅園", "見頃前")])
        self.assertEqual(self.names("試験梅園の梅は、まだつぼみです。"), {"ウメ"})

    def test_blooming_or_unknown_place_of_the_same_kind_wins(self):
        self.facts([self.cand("試験梅園", "見頃前"), self.cand("試験の丘", "見頃")])
        self.assertEqual(self.names("試験梅園と試験の丘の梅。"), set())
        self.facts([self.cand("試験梅園", "見頃前"), self.cand("試験の丘", None)])
        self.assertEqual(self.names("試験梅園と試験の丘の梅。"), set())

    def test_place_not_in_the_text_or_only_in_sources_is_not_counted(self):
        self.facts([self.cand("試験梅園", "見頃前")])
        self.assertEqual(self.names("試験の丘の梅が見頃です。"), set())
        self.assertEqual(self.names("梅が見頃です。\n\n出典\n・試験梅園 https://example.org/a"), set())

    def test_other_subjects_and_states_unchanged(self):
        self.facts([self.cand("試験梅園", "見頃過ぎ")])
        self.assertEqual(self.names("試験梅園の梅。"), set())

    def _page(self, cands, text):
        self.facts(cands)
        guide_photos.add_to_table([{"name": "ウメ", "scientific": "Prunus mume", "taxon_id": 990001, "checked_on": "2026-12-11"}], theme="花", env=self.env)
        row = guide_photos.load_table(self.env)["ウメ"]
        guide_photos.save_photo({"ext": "jpeg", "data": jpeg(), "meta": {
            "image_type": "jpeg", "license": "CC BY", "attribution": "撮影者1", "photo_page": "https://www.inaturalist.org/photos/1",
            "taxon_id": row["taxon_id"], "name": "ウメ", "scientific": row["scientific"], "state": "開花", "source": None}}, self.env)
        doc = {"saved_at": "2026-12-11T09:00:00+09:00", "brief": BID, "question": "梅の名所は?", "text": text}
        r = GAP.make(doc, datetime.fromisoformat("2026-12-11T10:00:00+09:00"), self.env, fetch=False)
        return open(r["path"], encoding="utf-8").read(), r

    def test_page_caption_says_the_photo_is_in_bloom(self):
        html, r = self._page([self.cand("試験梅園", "見頃前")], "試験梅園の梅は、まだつぼみです。")   # 2026-12-12 finish §2: 1 字の「梅」も種として読む(12/12 続きで「ウメ」にしたのを戻した。名所の名前の中の「梅」は数えない)
        self.assertEqual(r["species"], [{"name": "ウメ", "photo": True}])           # 写真は外さない
        self.assertIn(NOTE + "写真: 撮影者1", html)

    def test_page_without_buds_is_unchanged(self):
        html, _r = self._page([self.cand("試験梅園", "見頃")], "試験梅園の梅が見頃です。")
        self.assertNotIn(NOTE, html)


    def test_sections_page_and_the_check_before_publishing(self):
        """総合ページ(花と野鳥の見出し。今週末のおすすめの形)でも、咲く前の場所の花の写真だけに付く。公開前の確かめの結果は同じ。"""
        def run(state):
            self.facts([self.cand("試験梅園", state)])
            w = GB.brief_dir(self.env) / f"{BID}.work"
            facts = json.loads((w / "facts.json").read_text(encoding="utf-8"))
            facts["subjects"]["birds"] = {"candidates": [{"name": "試験池", "park_birds": [{"name": "カワセミ"}]}]}
            (w / "facts.json").write_text(json.dumps(facts, ensure_ascii=False), encoding="utf-8")
            guide_photos.add_to_table([{"name": "ウメ", "scientific": "Prunus mume", "taxon_id": 990001, "checked_on": "2026-12-11"}], theme="花", env=self.env)
            for name, tid in (("ウメ", 990001), ("カワセミ", guide_photos.load_table(self.env)["カワセミ"]["taxon_id"])):
                guide_photos.save_photo({"ext": "jpeg", "data": jpeg() + name.encode(), "meta": {
                    "image_type": "jpeg", "license": "CC BY", "attribution": "撮影者" + name, "photo_page": f"https://www.inaturalist.org/photos/{tid}",
                    "taxon_id": tid, "name": name, "scientific": "x", "state": "開花", "source": None}}, self.env)
            doc = {"saved_at": "2026-12-11T09:00:00+09:00", "brief": BID, "question": "今週末のおすすめは?",
                   "text": "## 花\n試験梅園の梅は、まだつぼみです。\n\n## 野鳥\n試験池でカワセミが見られます。\n"}   # 2026-12-12 finish §2: 1 字の「梅」も種として読む(12/12 続きで「ウメ」にしたのを戻した)
            self.assertIsNotNone(GAP.section_plan(doc, self.env))
            r = GAP.make(doc, datetime.fromisoformat("2026-12-11T10:00:00+09:00"), self.env, fetch=False)
            return open(r["path"], encoding="utf-8").read(), r["check"]
        html, chk = run("見頃前")
        self.assertIn(NOTE + "写真: 撮影者ウメ", html)
        self.assertNotIn(NOTE + "写真: 撮影者カワセミ", html)
        html2, chk2 = run("見頃")
        self.assertNotIn(NOTE, html2)
        self.assertEqual(chk, chk2)
        self.assertTrue(chk["ok"])


if __name__ == "__main__":
    unittest.main()
