"""年末年始の仕上げ(指示書 biyori-newyear-instructions-20261226)。通信しない。"""
import unittest
from datetime import date
import helpers as H  # noqa: F401  (通信禁止)
from ikimonobiyori import answer_plan as AP, closures as C, event_picks as EP, guide_brief as GB, observations as O, page_tiers as PT


def D(*a):
    return date(*a)


SPOTS = {s["id"]: s for s in O.load_spots()["spots"]} if hasattr(O, "load_spots") else PT._spots()


class ClosedDaysData(unittest.TestCase):
    """第1部: 足した休園日。"""

    def spot(self, **k):
        return next(s for s in SPOTS.values() if s.get("closed") and all(s.get(a) == b for a, b in k.items()))

    def test_year_written_only_that_year(self):
        t = self.spot(name="三溪園")["closed"]["text"]
        for d in range(26, 32):
            self.assertIs(C.evaluate(t, D(2026, 12, d))["closed"], True)
        self.assertIs(C.evaluate(t, D(2026, 12, 25))["closed"], False)
        self.assertIs(C.evaluate(t, D(2027, 1, 1))["closed"], False)
        self.assertIs(C.evaluate(t, D(2027, 12, 26))["closed"], False)                     # 年が書いてあれば、その年だけ

    def test_center_only_closures_keep_the_place(self):
        for pid in ("obs-yacho-0010", "obs-yacho-0008"):
            s = SPOTS[pid]
            r = {"name": s["name"], "prefecture": s["prefecture"], "subject": "birds", "place_id": "ikimonobiyori:" + pid, "outlook": "見頃中の見込み", "basis": "typical"}
            for a, b in ((D(2027, 1, 2), D(2027, 1, 3)), (D(2026, 12, 31), D(2027, 1, 1))):
                self.assertEqual(PT.tier_of(r, [], a, PT.policy(), last=b)[0], "typical", s["name"])
            row = {"name": s["name"], "closed": s["closed"], "closed_on": O.closed_on(s, [D(2026, 12, 31), D(2027, 1, 1)])}
            self.assertTrue(all(x["closed"] is True for x in row["closed_on"]))              # センターは休み
            self.assertTrue(AP._facility_only(row))                                          # 場所は休みにしない(計画でも外さない)
        self.assertFalse(AP._facility_only({"closed": {"text": "毎週月曜"}}))
        self.assertFalse(AP._facility_only({}))

    def test_kitamoto_hours_in_new_year(self):
        s = SPOTS["obs-yacho-0008"]
        self.assertIn("16時まで", s["hours"]["text"])
        self.assertEqual([x["closed"] for x in O.closed_on(s, [D(2027, 1, 2), D(2027, 1, 3)])], [False, False])


if __name__ == "__main__":
    unittest.main()
