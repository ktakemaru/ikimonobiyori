"""2026-11-30(指示書 biyori-stage4-followup 2-1。I7): 施設の新しい発信の事実に、名所の名前(place)と観察の日付(observed)が入る。合成データ(通信しない)。

同じ施設(高尾ビジターセンター)の古い現況と新しい現況がある名所で、新しい発信が今までの形の答えの行(「…と発信しています。」)から
先に事実になっていても、place・observed が null のまま残らない。文・候補の現況は変えない。"""
import unittest
from datetime import datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 11, 28, 9, 0, tzinfo=JST)
STATE = "麓・中腹・山頂・もみじ台散り始め、ケーブルカー沿線7割"
LINE = f"高尾ビジターセンターは、11/27時点で「{STATE}」と発信しています。"


class NewVcFactGetsPlace(unittest.TestCase):
    def setUp(self):
        import os
        import shutil
        import tempfile
        from unittest import mock
        d = tempfile.mkdtemp(prefix="ikimono-test-vc-")          # 施設の記録を、ほかのテストと分けた置き場に書く(同じ施設の記録がほかのテストの前提を変えないように)
        self.addCleanup(shutil.rmtree, d, True)
        patch = mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": d})
        patch.start()
        self.addCleanup(patch.stop)
        from ikimonobiyori import visitor_centers as VC
        VC.record_reports([
            {"center": "takao-vc", "date": "2026-11-06", "state": "色づき始め", "url": "https://takaovc.ces-net.jp/?p=7758"},
            {"center": "takao-vc", "date": "2026-11-27", "state": STATE, "url": "https://takaovc.ces-net.jp/"},
        ])
        self.c = GB.cfg()
        self.cands = [{"name": "高尾山", "city": "八王子市"}]

    def _facts(self):
        F = GB._Facts(self.c, set())
        F.add("current", "高尾山: 色づき始め(11/6時点、高尾ビジターセンター)", place="高尾山", source="高尾ビジターセンター",
              url="https://takaovc.ces-net.jp/?p=7758", source_class="official", observed="2026-11-06")
        F.add("current", LINE, source="高尾ビジターセンター", url="https://takaovc.ces-net.jp/?p=7758", source_class="official")   # _line_facts の形
        return F

    def test_line_fact_gets_place_and_observed(self):
        F = self._facts()
        GB._vc_facts(F, "今週末、高尾山に登って紅葉も見たい", self.cands, NOW, None, self.c)
        new = [f for f in F.rows if f["kind"] == "current" and STATE in f["content"]]
        self.assertEqual(len(new), 1)
        self.assertEqual(new[0]["place"], "高尾山")
        self.assertEqual(new[0]["observed"], "2026-11-27")      # 記録の年つきの日付
        self.assertEqual(new[0]["content"], LINE)                # 文は変えない(状態を 1 つの語にまとめない)
        self.assertNotIn("11/6時点", " ".join(f["content"] for f in F.rows if f["kind"] == "current"))   # 古い現況は今までどおり外す

    def test_place_only_when_a_candidate_has_the_name(self):
        F = self._facts()
        GB._vc_facts(F, "今週末、八王子市で紅葉を見たい", [{"name": "どこかの公園", "city": "八王子市"}], NOW, None, self.c)
        new = next(f for f in F.rows if STATE in f["content"])
        self.assertIsNone(new["place"])                          # 候補の名前と同じ語が無ければ、場所は推測しない
        self.assertEqual(new["observed"], "2026-11-27")

    def test_existing_values_are_kept(self):
        F = GB._Facts(self.c, set())
        F.add("current", LINE, place="高尾山(八王子市)", source="高尾ビジターセンター", url="https://takaovc.ces-net.jp/?p=7758",
              source_class="official", observed="2026-11-27")
        GB._vc_facts(F, "今週末、高尾山に登って紅葉も見たい", self.cands, NOW, None, self.c)
        row = next(f for f in F.rows if STATE in f["content"])
        self.assertEqual(row["place"], "高尾山(八王子市)")

    def test_other_state_on_the_same_day_is_not_linked(self):
        F = GB._Facts(self.c, set())
        F.add("current", "高尾ビジターセンターは、11/27時点で「別の語」と発信しています。", source="高尾ビジターセンター",
              url="https://takaovc.ces-net.jp/?p=7758", source_class="official")
        GB._vc_facts(F, "今週末、高尾山に登って紅葉も見たい", self.cands, NOW, None, self.c)
        row = next(f for f in F.rows if "別の語" in f["content"])
        self.assertIsNone(row["place"])
        self.assertIsNone(row["observed"])


if __name__ == "__main__":
    unittest.main()
