"""指示書 ume-places §4(本人の決定 2 番・案C 2026-12-14): 本人が行って確かめた名所(ガイドの記録の origin: user)は、
名所の一覧を上限で切るときに落とさない。湯島天満宮を本人の現地確認つきの梅の名所として記録した。合成の行と手元のカタログ(通信しない)。"""
import json
import pathlib
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide
from ikimonobiyori import season_place as SP

JST = timezone(timedelta(hours=9))


def row(name, km, start, visited=False):
    r = {"name": name, "km": km, "km_estimated": False, "start": start, "end": start, "season": "試験", "prefecture": "東京都",
         "city": "試験市", "kinds": ["梅"], "from": "catalog"}
    if visited:
        r["user_visited"] = True
    return r


OFF = {"near_km": {"value": None}, "near_n": {"value": None}}


class VisitedIsKept(unittest.TestCase):
    def test_visited_place_is_not_dropped(self):
        rows = [row("A", 100, "01-01"), row("B", 100, "01-10"), row("C", 100, "01-20"), row("本人", 100, "03-01", True)]
        kept = SP.cap_rows(rows, 3, dict(SP.cfg(), cap_keep=OFF))
        self.assertEqual([r["name"] for r in kept], ["A", "B", "本人"])        # ほかの名所(後ろの C)から外す

    def test_only_visited_over_the_limit_keeps_the_order(self):
        rows = [row(f"本人{i}", 100, f"0{i + 1}-01", True) for i in range(4)]
        kept = SP.cap_rows(rows, 3, dict(SP.cfg(), cap_keep=OFF))
        self.assertEqual([r["name"] for r in kept], ["本人0", "本人1", "本人2"])

    def test_visited_place_without_season_is_kept(self):
        """時期の分からない名所の枠(上限 max_unknown_items)でも、本人の名所は落とさない(近い名所の決まりは当てない)。"""
        rows = [dict(row(n, 100, None), season=None) for n in "ABCDEFG"] + [dict(row("本人", 100, None, True), season=None)]
        c = dict(SP.cfg(), max_items=3, max_unknown_items=2, cap_keep={"near_km": {"value": 500}, "near_n": {"value": 3}})
        sel, _ = SP.select(rows, "横浜", c=c)
        self.assertEqual([r["name"] for r in sel], ["A", "本人"])

    def test_without_visited_unchanged(self):
        rows = [row("A", 100, "01-01"), row("B", 100, "01-10"), row("C", 100, "01-20"), row("D", 100, "03-01")]
        self.assertEqual(SP.cap_rows(rows, 3, dict(SP.cfg(), cap_keep=OFF)), rows[:3])


class YushimaTenmangu(unittest.TestCase):
    def test_committed_catalog_marks_yushima(self):
        e = next(e for e in guide.committed_entries() if e["name"] == "湯島天満宮" and e.get("scope") == "place")
        self.assertTrue(e.get("user_visited"))

    def test_yushima_is_in_the_ume_answer(self):
        from ikimonobiyori import answer_run as AR
        with tempfile.TemporaryDirectory() as d:
            res = AR.run("梅の名所を教えて", now=datetime(2026, 12, 14, 7, tzinfo=JST), workdir=pathlib.Path(d) / "w")
        text = res["text"] if isinstance(res, dict) else str(res)
        self.assertIn("**湯島天満宮**", text)


class UserRecordOnTheSameUrl(unittest.TestCase):
    """同じ名所・同じ URL の記録があっても、本人の現地確認(origin: user)は印だけを移す(先の記録の事実は変えない)。"""

    def test_all_records_moves_the_mark(self):
        a = {"scope": "place", "theme": "花", "prefecture": "東京都", "name": "試験の梅園", "url": "https://x.example.jp/a", "origin": "search", "note": "先"}
        b = dict(a, origin="user", note="後")
        with mock.patch.object(guide, "_jsonl", side_effect=lambda p: [a, b] if p == guide.RECORDS_PATH else []):
            recs = guide.all_records(include_runtime=False, annotated=False)
        self.assertEqual(len(recs), 1)
        self.assertEqual((recs[0]["origin"], recs[0]["note"]), ("user", "先"))

    def test_record_candidate_keeps_a_user_record(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"IKIMONOBIYORI_DATA_DIR": d}
            it = {"scope": "place", "theme": "花", "prefecture": "東京都", "municipality": "試験区", "name": "試験の梅園", "kinds": ["梅"],
                  "url": "https://x.example.jp/a"}
            n1, _, _ = guide.record_candidates([it], env=env)
            n2, _, _ = guide.record_candidates([dict(it, origin="user")], env=env)
            n3, _, _ = guide.record_candidates([dict(it, origin="user")], env=env)
            lines = (pathlib.Path(d) / "guide" / "candidates.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual((n1, n2, n3), (1, 1, 0))
        self.assertEqual([json.loads(x)["origin"] for x in lines], ["search", "user"])


if __name__ == "__main__":
    unittest.main()
