"""指示書 ume-places-user-visits §2(本人の決定 1 番 2026-12-14): 出発地に近い名所を残す決まりの値は 30km 以内・3 件。
手元のカタログ(通信しない)で、「梅の名所を教えて」に池上梅園が残ることを、横浜からと東京からで確かめる。"""
import pathlib
import tempfile
import unittest
from datetime import datetime, timezone, timedelta

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import season_place as SP

JST = timezone(timedelta(hours=9))


def ume_answer(question):
    from ikimonobiyori import answer_run as AR
    with tempfile.TemporaryDirectory() as d:
        res = AR.run(question, now=datetime(2026, 12, 14, 7, tzinfo=JST), workdir=pathlib.Path(d) / "w")
    return res["text"] if isinstance(res, dict) else str(res)


class NearValues(unittest.TestCase):
    def test_values_are_the_decided_ones(self):
        keep = SP.cfg()["cap_keep"]
        self.assertEqual((keep["near_km"]["value"], keep["near_n"]["value"]), (30, 3))
        self.assertFalse(keep["near_km"]["provisional"])
        self.assertFalse(keep["near_n"]["provisional"])

    def test_ikegami_stays_from_yokohama(self):
        self.assertIn("**池上梅園**", ume_answer("梅の名所を教えて"))

    def test_ikegami_stays_from_tokyo(self):
        self.assertIn("**池上梅園**", ume_answer("東京から梅の名所を教えて"))


if __name__ == "__main__":
    unittest.main()
