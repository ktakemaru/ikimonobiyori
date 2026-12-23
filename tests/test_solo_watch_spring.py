"""春(3〜5 月)の「自分でできる観察」(本人の依頼 2026-12-24)。通信しない。"""
import unittest
from datetime import date, datetime, timedelta

import helpers  # noqa: F401  通信禁止

from ikimonobiyori import guide_brief as GB
from ikimonobiyori import solo_watch as SW

MIN_CHOICES = 4


def names(day):
    return {x["name"] for x in SW.load()["items"] if GB._covers(x["window"], [day.strftime("%m-%d")])}


class Spring(unittest.TestCase):
    def test_every_spring_day_has_choices(self):
        d = date(2027, 3, 1)
        while d <= date(2027, 5, 31):
            self.assertGreaterEqual(len(names(d)), MIN_CHOICES, d)
            d += timedelta(days=1)

    def test_not_three_weeks_in_a_row(self):
        """時期の境目では候補の数が変わり、同じものが 2 週続くことはある。"""
        days = [date(2027, 3, 6) + timedelta(weeks=i) for i in range(13)]
        got = [SW.pick(d)["name"] for d in days]
        self.assertFalse(any(a == b == c for a, b, c in zip(got, got[1:], got[2:])), got)
        self.assertGreaterEqual(len(set(got)), MIN_CHOICES, got)

    def test_seasons_do_not_mix(self):
        self.assertNotIn("フジの花房くらべ", names(date(2027, 3, 6)))
        self.assertNotIn("冬の赤い実さがし", names(date(2027, 3, 6)))
        self.assertNotIn("ウグイスの声さがし", names(date(2027, 2, 27)))
        self.assertEqual(names(date(2027, 6, 5)), set())

    def test_added_to_open_question_in_april(self):
        c = GB.cfg()
        F = GB._Facts(c, set())
        cond = {"route": "plan", "periods": [["2027-04-10", "2027-04-11"]], "subjects": ["autumn_leaves", "flowers", "birds"]}
        got = SW.add(F, "今週末のおすすめを教えて", cond, datetime.fromisoformat("2027-04-08T12:00:00+09:00"), c)
        self.assertIn(got["name"], names(date(2027, 4, 10)))
        self.assertIn(got["name"], F.rows[0]["content"])


if __name__ == "__main__":
    unittest.main()
