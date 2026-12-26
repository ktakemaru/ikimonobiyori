"""2026-12-27 の指示書(auto-20261227)第1部: 1 月の行き先に効く直し。"""
import unittest
from datetime import date

import nonet  # noqa: F401
from ikimonobiyori import festivals as FE, observations as O


def _cand(name, subject="flowers"):
    return next(c for c in O.all_candidates(subject) if c["name"] == name)


class Yadoriki(unittest.TestCase):
    """1-1 寄ロウバイまつり。"""

    def test_the_2027_festival_is_on_the_place(self):
        ev = _cand("寄ロウバイ園")["events"]
        self.assertEqual([(e["name"], e["start"], e["end"]) for e in ev], [("第15回寄ロウバイまつり", "2027-01-16", "2027-02-14")])

    def test_hours_and_fee_are_written_until_the_last_day(self):
        got = " ".join(x["text"] for x in FE.practical_for("hana-0048", date(2027, 1, 10)))
        self.assertIn("9:00〜16:00", got)
        self.assertIn("500円", got)
        self.assertEqual(FE.practical_for("hana-0048", date(2027, 2, 15)), [])
