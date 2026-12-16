"""種を名指しした質問で、順位の表を聞かれた種の名所で絞る(2026-12-16 の指示書 5-3。仮置き)。通信しない。一時のデータ置き場にだけ書く。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)
from test_cand_subject import NOW, _Env

from ikimonobiyori import guide_brief as GB


def ranked(*names):
    return [{"rank": i + 1, "name": n} for i, n in enumerate(names)]


class Filter(unittest.TestCase):
    Q = "ロウバイを見に行きたい"

    def run_(self, cands, sprows, facts=()):
        return GB._species_rank_filter(self.Q, cands, [{"name": n} for n in sprows], list(facts), GB.cfg())

    def test_ranked_rows_without_the_species_are_dropped(self):
        facts = [{"kind": "current", "place": "試験の森(作り物)", "content": "試験の森(作り物): ロウバイが咲き始め"},
                 {"kind": "current", "place": "試験のばら園(作り物)", "content": "試験のばら園(作り物): バラが見ごろ"}]
        cands = ranked("試験のばら園(作り物)", "試験の森(作り物)", "試験の丘(作り物)") + [{"rank": None, "name": "試験の梅園(作り物)"}]
        keep, off, asked = self.run_(cands, ["試験の丘(作り物)", "試験の梅園(作り物)"], facts)
        self.assertEqual([(r["rank"], r["name"]) for r in keep], [(1, "試験の森(作り物)"), (2, "試験の丘(作り物)"), (None, "試験の梅園(作り物)")])
        self.assertEqual(off, ["試験のばら園(作り物)"])
        self.assertIsNotNone(asked)

    def test_place_name_alone_is_not_evidence(self):
        facts = [{"kind": "current", "place": "ロウバイ通り", "content": "ロウバイ通り: バラが見ごろ"}]
        cands = ranked("ロウバイ通り") + [{"rank": None, "name": n} for n in ("試験甲", "試験乙", "試験丙")]
        self.assertEqual(self.run_(cands, ["試験甲", "試験乙", "試験丙"], facts)[1], ["ロウバイ通り"])

    def test_fewer_than_three_places_are_not_filtered(self):
        cands = ranked("試験のばら園(作り物)") + [{"rank": None, "name": n} for n in ("試験甲", "試験乙")]
        keep, off, asked = self.run_(cands, ["試験甲", "試験乙"])
        self.assertEqual((keep, off), (cands, []))
        self.assertIsNotNone(asked)

    def test_no_species_or_no_rank_does_nothing(self):
        cands = ranked("試験のばら園(作り物)")
        self.assertEqual(self.run_(cands, []), (cands, [], None))
        rows = [{"rank": None, "name": "試験甲"}]
        self.assertEqual(self.run_(rows, ["試験甲"]), (rows, [], None))


class Briefs(unittest.TestCase):
    def build(self, q, low=None):
        from unittest import mock
        import copy
        c = copy.deepcopy(GB.cfg())
        if low:
            c["species_rank_filter"]["min_places"]["value"] = low
        with _Env(), mock.patch.object(GB, "cfg", lambda: c):
            d = GB.build(q, now=NOW)
            return d, GB.render_md(d)

    def test_named_species(self):
        d, _ = self.build("白鳥を見に行きたい")
        self.assertTrue(d["candidates"])
        self.assertFalse([r["name"] for r in d["candidates"] if r["rank"] is not None and r["name"] == "明治神宮"])
        ranks = [r["rank"] for r in d["candidates"] if r["rank"] is not None]
        self.assertEqual(ranks, list(range(1, len(ranks) + 1)))

    def test_few_places_keep_the_table_with_a_note(self):
        d, md = self.build("白鳥を見に行きたい", low=99)
        self.assertTrue(any(r["rank"] is not None for r in d["candidates"]))
        self.assertRegex(md, r"## 候補と順位\n\nハクチョウの名所は \d+ 件です")

    def test_open_question_is_unchanged(self):
        d, md = self.build("野鳥のおすすめ")
        self.assertGreater(len([r for r in d["candidates"] if r["rank"] is not None]), 5)
        self.assertNotIn("の名所は ", md.split("## 確かめた事実")[0].split("## 候補と順位")[1])


if __name__ == "__main__":
    unittest.main()
