"""指示書 ume-places §2(本人の決定 1 番 2026-12-14): 種の全体の目安の文で、時期の間に時期でない月があれば分けて書く。
つながった時期は今までどおり 1 つの幅、時期が 1 つの種は変わらない。合成の行と手元のカタログ(通信しない)。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import season_place as SP


def rows(*ws):
    return [{"start": a, "end": b, "season": "試験"} for a, b in ws]


class LeadText(unittest.TestCase):
    def setUp(self):
        self.t = SP.cfg()["text"]

    def test_separate_windows_are_split(self):
        self.assertEqual(SP.lead_text("冬桜", rows(("10-21", "12-10"), ("11-11", "12-20"), ("04-01", "04-20")), self.t),
                         "冬桜は、例年10月〜12月と4月が目安です。")

    def test_split_across_new_year(self):
        self.assertEqual(SP.lead_text("水仙", rows(("12-01", "01-31"), ("03-01", "04-10")), self.t),
                         "水仙は、例年12月〜1月と3月〜4月が目安です。")

    def test_joined_windows_are_one_span(self):
        self.assertEqual(SP.lead_text("梅", rows(("01-01", "02-28"), ("02-11", "03-31")), self.t), "梅は、例年1月〜3月が目安です。")

    def test_single_window_unchanged(self):
        self.assertEqual(SP.lead_text("桜", rows(("03-21", "04-10")), self.t), "桜は、例年3月〜4月が目安です。")
        self.assertEqual(SP.lead_text("藤", rows(("05-01", "05-20")), self.t), "藤は、例年5月が目安です。")
        self.assertEqual(SP.month_runs(rows(("03-21", "04-10"))), [SP.month_span(rows(("03-21", "04-10")))])

    def test_brief_lead_matches_classic(self):
        """資料の側(guide_materials.species_leads)も同じ文。"""
        from datetime import date
        from ikimonobiyori import guide_materials as GM
        sprows = [dict(r, species="冬桜") for r in rows(("10-21", "12-10"), ("04-01", "04-20"))]
        self.assertEqual(GM.species_leads(sprows, date(2026, 12, 14))["冬桜"][0], "冬桜は、例年10月〜12月と4月が目安です。")


if __name__ == "__main__":
    unittest.main()
