"""観察会の施設のある市区町村に、リポジトリの代表点があるか(箱根町・藤沢市。本人の依頼 2026-12-23)。通信しない。"""
import unittest

import helpers  # noqa: F401  (通信禁止)

from ikimonobiyori import event_picks, guide, origins
from ikimonobiyori import facility_events as FE


class FacilityPoints(unittest.TestCase):
    def test_every_approved_facility_has_a_committed_point(self):
        """データ置き場に無くても(ほかの PC でも)レーダーに出せるように、リポジトリの表だけで引ける。"""
        places = guide.load_places(include_runtime=False)
        facs = [f for f in FE.load()["facilities"] if f["approval"]["status"] == "approved" and f["id"].endswith("-events")]
        self.assertTrue(facs)
        missing = [(f["name"], f.get("city")) for f in facs if (places.get((f["prefecture"], f["city"])) or {}).get("lat") is None]
        self.assertEqual(missing, [])

    def test_fujisawa_is_an_origin_and_hakone_has_a_distance_point(self):
        self.assertEqual(origins.from_argument("藤沢"), "藤沢")
        self.assertEqual(origins.municipal_point("箱根町"), {"lat": 35.23, "lon": 139.11})

    def test_mark_uses_the_point(self):
        row = {"title": "試験の観察会", "facility": "試験の施設", "facility_id": "x", "when": "1月23日(土)", "signup_text": "", "lat": 35.23, "lon": 139.11}
        m = event_picks.marks({"event_picks": [row]})[0]
        self.assertEqual((m["lat"], m["lon"]), (35.23, 139.11))


if __name__ == "__main__":
    unittest.main()
