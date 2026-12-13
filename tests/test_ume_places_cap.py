"""指示書 ume-places §3(本人の決定 2 番・案B 2026-12-14): 名所の一覧を上限で切るとき、出発地に近い名所を必ず残す共通の決まり。
合成の行(通信しない)。値は設定 cap_keep(near_km・near_n)。値が無ければ今までどおり。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import season_place as SP
from ikimonobiyori import guide_materials as GM


def row(name, km, start, season="試験"):
    return {"name": name, "km": km, "km_estimated": False, "start": start, "end": start, "season": season, "prefecture": "東京都",
            "city": "試験市", "kinds": ["梅"], "from": "catalog"}


ROWS = [row("遠いA", 120, "01-01"), row("遠いB", 110, "01-10"), row("遠いC", 100, "01-20"), row("近いD", 20, "02-10"), row("近いE", 30, "02-20")]


def conf(km=50, n=3, **kw):
    return dict(SP.cfg(), max_items=3, cap_keep={"near_km": {"value": km}, "near_n": {"value": n}}, **kw)


class CapRows(unittest.TestCase):
    def test_near_places_are_not_dropped(self):
        kept = SP.cap_rows(ROWS, 3, conf())
        self.assertEqual([r["name"] for r in kept], ["遠いA", "近いD", "近いE"])      # 表示の順は元の順(咲き始めの早い順)のまま

    def test_without_near_places_unchanged(self):
        far = ROWS[:3] + [row("遠いF", 90, "03-01")]
        self.assertEqual(SP.cap_rows(far, 3, conf()), far[:3])

    def test_values_unset_is_unchanged(self):
        c = dict(SP.cfg(), cap_keep={"near_km": {"value": None}, "near_n": {"value": None}})
        self.assertEqual(SP.cap_rows(ROWS, 3, c), ROWS[:3])

    def test_near_n_limits_the_guarantee(self):
        kept = SP.cap_rows(ROWS, 3, conf(n=1))
        self.assertEqual([r["name"] for r in kept], ["遠いA", "遠いB", "近いD"])

    def test_select_uses_the_rule_for_dated_places(self):
        rows, _ = SP.select(ROWS, "横浜", c=conf())
        self.assertIn("近いD", [r["name"] for r in rows])

    def test_spread_rows_keeps_near_places(self):
        from unittest import mock
        c = conf()
        with mock.patch.object(SP, "cfg", lambda: c):
            picked = GM.spread_rows(ROWS, "試験の花", 3, {})
        self.assertIn("近いD", [r["name"] for r in picked])
        self.assertIn("近いE", [r["name"] for r in picked])


if __name__ == "__main__":
    unittest.main()
