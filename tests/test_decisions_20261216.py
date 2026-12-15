"""2026-12-16 の指示書(第5部 5-2。仮置き)の小さい直し。通信しない。一時のデータ置き場にだけ書く。"""
import unittest
from datetime import date, datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import answer_run as AR

JST = timezone(timedelta(hours=9))


def at(*a):
    return datetime(*a, tzinfo=JST)


class YearEnd(unittest.TestCase):
    """#5: 「年末年始」は 12/28〜1/4。"""

    def days(self, now, q="年末年始のおすすめを教えて"):
        periods, defaulted = AR.resolve_dates(q, now)
        self.assertEqual((len(periods), defaulted), (1, False))
        return periods[0][0], periods[0][-1], len(periods[0])

    def test_december_reads_this_year_end(self):
        self.assertEqual(self.days(at(2026, 12, 16, 10)), (date(2026, 12, 28), date(2027, 1, 4), 8))
        self.assertEqual(self.days(at(2026, 7, 1, 10)), (date(2026, 12, 28), date(2027, 1, 4), 8))

    def test_inside_the_period_counts_the_rest(self):
        self.assertEqual(self.days(at(2026, 12, 30, 9)), (date(2026, 12, 30), date(2027, 1, 4), 6))
        self.assertEqual(self.days(at(2026, 12, 31, 18)), (date(2027, 1, 1), date(2027, 1, 4), 4))      # 16:00 以降は明日から
        self.assertEqual(self.days(at(2027, 1, 2, 9)), (date(2027, 1, 2), date(2027, 1, 4), 3))

    def test_after_january_4_reads_the_next_year_end(self):
        self.assertEqual(self.days(at(2027, 1, 5, 9)), (date(2027, 12, 28), date(2028, 1, 4), 8))

    def test_other_words_are_unchanged(self):
        self.assertEqual(AR.resolve_dates("今週末のおすすめ", at(2026, 12, 16, 10))[0], [[date(2026, 12, 19), date(2026, 12, 20)]])
        self.assertEqual(AR.resolve_dates("2月の週末、梅を見たい", at(2026, 12, 16, 10))[0], [[date(2027, 2, 13), date(2027, 2, 14)]])


if __name__ == "__main__":
    unittest.main()
