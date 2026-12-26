"""[仮] 2026-12-27: 日付を 2 日以上挙げた質問(「1/16・17の週末」)を、その日の質問として読む。通信しない。"""
import unittest
from datetime import date, datetime

import nonet  # noqa: F401
from ikimonobiyori import answer_run as AR

NOW = datetime.fromisoformat("2026-12-27T02:00:00+09:00")


def days(q):
    return [[d.strftime("%m-%d") for d in p] for p in AR.resolve_dates_info(q, NOW)["periods"]]


class ExplicitDays(unittest.TestCase):
    def test_two_days_before_the_word_weekend(self):
        for q in ("1/16・17の週末のおすすめは?", "1月16日・17日のおすすめは?", "1/16・1/17のおすすめは?", "1/16(土)・17(日)のおすすめ", "1/16〜17の週末", "1/16と17", "1/16の週末"):
            self.assertEqual(days(q), [["01-16", "01-17"]], q)

    def test_a_range_is_every_day(self):
        for q in ("1/9〜11の連休のおすすめは?", "1月9日から11日の連休のおすすめは?"):
            self.assertEqual(days(q), [["01-09", "01-10", "01-11"]], q)
        self.assertEqual(days("12/30〜1/2のおすすめ"), [["12-30", "12-31", "01-01", "01-02"]])
        self.assertEqual(AR.resolve_dates_info("12/30〜1/2のおすすめ", NOW)["periods"][0][-1], date(2027, 1, 2))

    def test_separate_days_are_separate_periods(self):
        self.assertEqual(days("1/16・1/23のおすすめ"), [["01-16"], ["01-23"]])

    def test_other_questions_are_read_as_before(self):
        for q, want in (("今週末のおすすめは?", ["12-27"]), ("週末のおすすめは?", ["12-27"]), ("来週末のおすすめは?", ["01-02", "01-03"]),
                        ("来週末(1/2・1/3)のおすすめは?", ["01-02", "01-03"]), ("1/16のおすすめは?", ["01-16"]), ("2月の週末", ["02-13", "02-14"]),
                        ("1/16、3か所教えて", ["01-16"]), ("1/9から3日間", ["01-09"]), ("1/16・17時に出発", ["01-16"]), ("1月1日から31日の花", ["01-01"])):
            self.assertEqual(days(q), [want], q)
