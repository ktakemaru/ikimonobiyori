"""次の直し(指示書 biyori-next-instructions-20261226)。通信しない。"""
import unittest
from datetime import date
import helpers as H  # noqa: F401  (通信禁止)
from ikimonobiyori import closures as C, page_tiers as PT


def D(*a):
    return date(*a)


CENTER = {"name": "神奈川県自然環境保全センター", "prefecture": "神奈川県", "subject": "flowers", "outlook": "見頃中の見込み", "basis": "typical"}
BIRDS = {"name": "東京港野鳥公園", "prefecture": "東京都", "subject": "birds", "place_id": "ikimonobiyori:obs-yacho-0011", "outlook": "見頃中の見込み", "basis": "typical"}


class ClosedDays(unittest.TestCase):
    """第1部: 休園日の決まりで、対象の日が全部休みの場所を出さない。"""

    def tier(self, r, a, b, P=None):
        return PT.tier_of(r, [], a, P or PT.policy(), last=b)

    def test_hidden_when_closed_on_every_day(self):
        for r in (CENTER, BIRDS):
            t, why, cl = self.tier(r, D(2027, 1, 2), D(2027, 1, 3))
            self.assertEqual((t, why), ("hidden", "closed"), r["name"])
            self.assertEqual(cl["text"], "1/2・1/3は休みです(公式の休園日の案内)")
            self.assertEqual(cl["until"], "2026-12-27")

    def test_shown_when_open_on_any_day(self):
        for r in (CENTER, BIRDS):
            self.assertEqual(self.tier(r, D(2026, 12, 26), D(2026, 12, 27))[0], "typical")
            self.assertEqual(self.tier(r, D(2027, 1, 4), D(2027, 1, 5))[0], "typical")         # 1/5 は開いている
        self.assertEqual(self.tier({**CENTER, "prefecture": "東京都"}, D(2027, 1, 2), D(2027, 1, 3))[0], "typical")      # 同じ名前の別の場所
        P = PT.policy()
        self.assertEqual(self.tier(CENTER, D(2027, 1, 2), D(2027, 1, 3), {**P, "closed_days": {**P["closed_days"], "enabled": False}})[0], "typical")

    def test_parks_you_can_still_enter(self):
        for pid, n in (("obs-yacho-0002", "舞岡公園"), ("obs-yacho-0003", "横浜自然観察の森")):           # 園の中の施設だけの休み
            r = {"name": n, "prefecture": "神奈川県", "subject": "birds", "place_id": "ikimonobiyori:" + pid, "outlook": "見頃中の見込み", "basis": "typical"}
            self.assertEqual(self.tier(r, D(2027, 1, 2), D(2027, 1, 3))[0], "typical", n)

    def test_reading_the_rules(self):
        ev = lambda t, *d: C.evaluate(t, D(*d))["closed"]
        self.assertTrue(ev("12月28日から1月4日", 2027, 1, 2))
        self.assertTrue(ev("12月26日～31日", 2026, 12, 27))
        self.assertFalse(ev("12月26日～31日", 2027, 1, 2))
        t = "2026年12月28日～2027年1月4日"
        self.assertTrue(ev(t, 2027, 1, 4))
        self.assertFalse(ev(t, 2027, 12, 29))                                                 # 年が書いてあれば、その年だけ
        self.assertIsNone(ev("年末年始は休園", 2027, 1, 2))                                      # 読めない書き方は推測しない
        self.assertIsNone(ev("毎週月曜日、祝日の翌日", 2027, 1, 12))

    def test_every_rule_in_the_table_is_readable(self):
        for x in PT.policy()["closed_days"]["places"]:
            self.assertTrue(C.parse(x["text"])["rules"], x["name"])
            self.assertTrue(x["url"].startswith("https://") and x["checked_on"] and x["publisher"] and x["prefecture"])


if __name__ == "__main__":
    unittest.main()
