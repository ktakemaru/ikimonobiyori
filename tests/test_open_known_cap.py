"""開いた質問の「手元の今年の現況」の上限を、対象ごとに分ける(2026-12-07 夜の自動運転 第7部 7-1)。通信しない。
12/7 の資料では、14 日以内の記録が 紅葉 43・花 13・野鳥 5 件あり、上限 20 件を 12/3〜12/6 の紅葉の記録が埋めて、
本埜白鳥の郷(野鳥・11/29)が押し出された。その並び(紅葉がどれも本埜より新しい)を作り物の記録で写す。
記録はすべて作り物(出どころの名前に「作り物」・ホストは example)。名所の名前と市町村だけは 12/7 の資料と同じ形にする。"""
import copy
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import current_status as CS
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import observations as O

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 7, 8, 0, tzinfo=JST)
Q = "今週末のおすすめを教えて"
HOST = "open-cap-test.example.jp"
SWAN = "本埜白鳥の郷"
CUT = "試験の紅葉の寺03(作り物)"                 # 12/3 の記録。紅葉の枠からあふれて入らない
KEPT = "試験の紅葉の寺00(作り物)"                # 12/6 の記録。入る


def rec(subject, name, city, pref, day, state, n):
    return {"subject": subject, "name": name, "city": city, "prefecture": pref, "state": state, "state_date": day,
            "url": f"https://{HOST}/{subject}/{n}", "publisher": "試験の観光協会(作り物)", "source_class": "official", "basis": "page"}


def records():
    out = []
    days = ["2026-12-06", "2026-12-05", "2026-12-04", "2026-12-03"]
    for i in range(43):                                   # 紅葉: どれも本埜の記録より新しい
        out.append(rec("autumn_leaves", f"試験の紅葉の寺{i:02d}(作り物)", "鎌倉市", "神奈川県", days[i % 4], "見頃", f"l{i}"))
    for i in range(13):
        out.append(rec("flowers", f"試験の花の園{i:02d}(作り物)", "三浦郡葉山町", "神奈川県", days[i % 4], "見頃", f"f{i}"))
    out.append(rec("birds", "試験の野鳥の公園(作り物)", "大田区", "東京都", "2026-12-06", "冬鳥が来ています", "b0"))
    out.append(rec("birds", SWAN, "印西市", "千葉県", "2026-11-29", "白鳥が86羽", "b1"))
    # 少し前の様子(14 日より前)の記録: 上限で切られる寺(12/3)と、入る寺(12/6)に 1 件ずつ
    out.append(rec("autumn_leaves", CUT, "鎌倉市", "神奈川県", "2026-11-15", "色づき始め", "old-cut"))
    out.append(rec("autumn_leaves", KEPT, "鎌倉市", "神奈川県", "2026-11-15", "色づき始め", "old-kept"))
    return out


_ORIG = GB.cfg


def _on():
    c = copy.deepcopy(_ORIG())
    c["official_hosts"] = list(c.get("official_hosts") or []) + [HOST]
    return c


class OpenKnownCap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="ikimono-open-cap-")
        cls.env = mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": cls.tmp.name})
        cls.env.start()
        GB._HOSTS = None
        with mock.patch.object(GB, "cfg", _on):
            r = O.record(records(), now=NOW - timedelta(hours=1))
            assert not r["rejected"], r["rejected"]
            cls.doc = GB.build(Q, now=NOW)
        GB._HOSTS = None

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        GB._HOSTS = None
        cls.tmp.cleanup()

    def open(self):
        return self.doc["current_status"]["open"]

    def test_swan_is_in_the_known_list(self):
        names = [k["name"] for k in self.open()["known"]]
        self.assertIn(SWAN, names)
        self.assertLessEqual(len(names), 20)

    def test_leaves_do_not_fill_every_slot(self):
        facts = {f["id"]: f for f in self.doc["facts"]}
        leaves = [k for k in self.open()["known"] if "紅葉の寺" in k["name"]]
        self.assertLess(len(leaves), 20)
        self.assertTrue(all(facts[k["fact"]]["kind"] == "current" for k in self.open()["known"]))


    def test_earlier_leaves_out_only_included_names(self):
        known = {k["name"] for k in self.open()["known"]}
        earlier = {k["name"] for k in self.open()["earlier"]}
        self.assertNotIn(CUT, known)
        self.assertIn(KEPT, known)
        self.assertIn(CUT, earlier)                   # 上限で切った名所は、少し前の様子に出てよい
        self.assertNotIn(KEPT, earlier)               # 入れた名所は、少し前の様子に出さない(今までどおり)


class CappedRecords(unittest.TestCase):
    OC = {"max_known": 5, "max_known_by_subject": {"value": {"autumn_leaves": 2, "birds": 1}}}

    def r(self, sj, n):
        return {"subject": sj, "_name": f"{sj}{n}"}

    def test_shares_first_then_newest(self):
        recs = [self.r("autumn_leaves", i) for i in range(6)] + [self.r("birds", 0)]
        got = [x["_name"] for x in CS.capped_records(recs, self.OC)]
        self.assertEqual(got, ["autumn_leaves0", "autumn_leaves1", "autumn_leaves2", "autumn_leaves3", "birds0"])   # 並びは新しい順のまま

    def test_one_subject_fills_the_whole_cap(self):
        recs = [self.r("autumn_leaves", i) for i in range(9)]
        self.assertEqual(len(CS.capped_records(recs, self.OC)), 5)

    def test_without_shares_is_the_old_cut(self):
        recs = [self.r("autumn_leaves", i) for i in range(6)] + [self.r("birds", 0)]
        self.assertEqual(CS.capped_records(recs, {"max_known": 5}), recs[:5])


if __name__ == "__main__":
    unittest.main()
