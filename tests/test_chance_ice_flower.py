"""条件つきの現象(氷の花)を、時期の中のおすすめに注意つきで出す(本人の依頼 2026-12-23)。合成データ(通信しない)。"""
import unittest
from datetime import datetime
from unittest import mock

import helpers  # noqa: F401  通信禁止

from ikimonobiyori import chance as CH
from ikimonobiyori import current_status as CS
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import page_tiers as PT

DEC = [["2026-12-26", "2026-12-27"]]
NOW = datetime.fromisoformat("2026-12-23T12:00:00+09:00")
SEEN = {"_name": "試験公園", "_pref": "東京都", "_city": "試験市", "_sd": "2026-12-23", "subject": "flowers", "kind": "シモバシラ", "part": "観察園",
        "state": "9時頃まで氷花を観察できました", "publisher": "試験公園管理者", "url": "https://park.example.org/news", "source_class": "official",
        "read_at": "2026-12-23T12:00:00+09:00"}


def run(question="今週末のおすすめを教えて", periods=DEC, recs=(), **cond):
    c = GB.cfg()
    F = GB._Facts(c, set())
    cands = []
    base = {"subjects": ["autumn_leaves", "flowers", "birds"], "periods": periods, "route": "plan"}
    with mock.patch.object(CS, "open_records", return_value=[dict(r) for r in recs]):
        blk = CH.add(F, question, {**base, **cond}, cands, NOW, None, c)
    return blk, cands, F.rows


class IceFlower(unittest.TestCase):
    def test_in_season_has_places_and_note(self):
        blk, cands, facts = run()
        self.assertEqual([b["name"] for b in blk], ["氷の花"])
        self.assertIn("高尾山", [r["name"] for r in cands])
        self.assertTrue(all("氷点下" in f["content"] for f in facts))

    def test_out_of_season_nothing(self):
        for d in ("2026-10-24", "2027-03-06", "2026-12-05"):
            self.assertEqual(run(periods=[[d, d]])[0], [], d)

    def test_place_window_is_per_place(self):
        names = [r["name"] for r in run(periods=[["2027-02-06", "2027-02-07"]])[1]]
        self.assertEqual(names, ["高尾山"])

    def test_this_year_record_becomes_this_year_tier(self):
        blk, cands, facts = run(recs=[SEEN])
        self.assertEqual(cands[0]["name"], "試験公園")
        doc = {"now": NOW.isoformat(), "dates": {"periods": DEC, "today": "2026-12-23"}, "candidates": cands, "facts": facts}
        PT.assign(doc, GB.cfg())
        self.assertEqual({r["name"]: r["page_tier"] for r in cands}["試験公園"], "this_year")
        self.assertEqual({r["name"]: r["page_tier"] for r in cands}["高尾山"], "typical")

    def test_not_for_other_questions(self):
        self.assertEqual(run("野鳥のおすすめは?", subjects=["birds"])[0], [])
        self.assertEqual(run("今週末、梅を見たい", subjects=["flowers"])[0], [])
        self.assertEqual(run("箱根のおすすめは?", area_names=["箱根"])[0], [])

    def test_verify_needs_mention_and_note(self):
        blk = run()[0]
        brief = {"conditional_phenomena": blk}
        code = lambda t: [e["code"] for e in CH.errors(t, brief)]
        self.assertEqual(code("水仙が咲き始めました。"), ["chance_missing"])
        self.assertEqual(code("高尾山では氷の花が見られます。"), ["chance_note_missing"])
        self.assertEqual(code("高尾山の氷の花は、気温が氷点下まで十分に下がった朝だけ見られます。"), [])
        self.assertEqual(CH.errors("水仙が咲き始めました。", {}), [])

    def test_same_name_uses_the_row_that_can_be_shown(self):
        cands = [{"name": "高尾山", "subject": "autumn_leaves", "page_tier": "hidden"}, {"name": "高尾山", "subject": "flowers", "page_tier": "typical"}]
        brief = {"candidates": cands, "facts": [], "page_tiers": {"max_places": 8, "max_species": 4, "shown": [], "more": [], "hidden": [], "notices": [], "status": {}}}
        plan = PT.page_plan(brief, "高尾山の氷の花", ["高尾山"])
        self.assertEqual(plan["hidden_named"], [])


if __name__ == "__main__":
    unittest.main()
