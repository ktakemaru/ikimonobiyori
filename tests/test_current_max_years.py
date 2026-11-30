"""2026-11-30(コンシェル段階 4 のあとの直しの返事 6 ア): 対象の日より 1 年以上前の状態の記録は、候補の今の状態(current)にしない。

県立座間谷戸山公園の「野鳥アルバム」の写真の撮影日(2002-11-30)が、今の状態の日付になっていた。記録は消さない(history には残る)。
値は data/observations/policy.yaml の freshness.current_max_years。合成データ(通信しない)。"""
import unittest
from datetime import date

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import catalog as catalog_mod
from ikimonobiyori import observations as O

POL = O.load_policy()
FIRST = date(2026, 11, 28)


def _row(state_date, state="アオサギ", norm="状態不明", read_at="2026-11-01T09:56:00+09:00"):
    return {"state": state, "state_norm": norm, "state_date": state_date, "read_at": read_at, "url": "https://example.invalid/album",
            "source_class": "official", "publisher": "テスト公園(野鳥アルバム)"}


class RecentEnough(unittest.TestCase):
    def test_value_is_in_the_policy(self):
        self.assertEqual(O._v(POL["freshness"]["current_max_years"]), 1)

    def test_boundary(self):
        self.assertFalse(O.recent_enough(_row("2002-11-30"), FIRST, POL))
        self.assertFalse(O.recent_enough(_row("2025-11-28"), FIRST, POL))      # ちょうど 1 年前は古い(コンシェルの 3-4 と同じ)
        self.assertTrue(O.recent_enough(_row("2025-11-29"), FIRST, POL))
        self.assertTrue(O.recent_enough(_row("2026-11-27"), FIRST, POL))

    def test_leap_day(self):
        self.assertFalse(O.recent_enough(_row("2027-02-28"), date(2028, 2, 29), POL))
        self.assertTrue(O.recent_enough(_row("2027-03-01"), date(2028, 2, 29), POL))

    def test_without_the_value_nothing_changes(self):
        pol = {**POL, "freshness": {k: v for k, v in POL["freshness"].items() if k != "current_max_years"}}
        self.assertTrue(O.recent_enough(_row("2002-11-30"), FIRST, pol))


class FactFor(unittest.TestCase):
    def _fact(self, rows):
        c = {"id": "test-park", "name": "テスト公園", "prefecture": "神奈川県", "city": "座間市", "typical": [], "events": []}
        return O.fact_for(c, rows, [FIRST, date(2026, 11, 29)], FIRST, "birds", POL, None, catalog_mod.load_policy())

    def test_old_album_date_is_not_the_current(self):
        f = self._fact([_row("2002-11-30"), _row("2002-10-27", state="オオホシハジロ")])
        self.assertIsNone(f["current"])
        self.assertTrue(f["current_unknown"])
        self.assertEqual(f["evidence"], "typical_only")

    def test_this_years_record_is_still_the_current(self):
        f = self._fact([_row("2002-11-30"), _row("2026-11-20", state="カワセミ")])
        self.assertEqual((f["current"]["state_raw"], f["current"]["state_date"]), ("カワセミ", "2026-11-20"))
        self.assertEqual([h["state_date"] for h in f["history"]], ["2002-11-30"])              # 古い記録は消さない


if __name__ == "__main__":
    unittest.main()
