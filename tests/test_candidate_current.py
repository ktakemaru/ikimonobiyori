"""日付つきの種の質問(species_dated)でも、資料の候補に入っている名所の、聞かれた対象と同じ対象の手元の今年の現況を事実にする
(2026-12-03。「今週末、ハクチョウが見られる場所は?」で、本埜白鳥の郷の 11/29 の公式の記録が資料に入らなかった)。通信しない。
記録はすべて作り物(出どころの名前に「作り物」・ホストは example)。名所の名前だけは資料の候補(カタログ)と同じにする。一時のデータ置き場にだけ書く。"""
import copy
import json
import os
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import current_status as CS
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import guide_verify as GV
from ikimonobiyori import observations as O

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=JST)
Q = "今週末、ハクチョウが見られる場所は?"
PLACE = "本埜白鳥の郷"                       # 資料の候補にある名所(種の名所のカタログ)
HOST = "swan-test.example.jp"
URL = f"https://{HOST}/hakucho"
SWAN = {"subject": "birds", "name": PLACE, "city": "印西市", "prefecture": "千葉県",
        "state": "23日の「86羽」が今のところの最大飛来数と掲示板に示されていた", "state_date": "2026-11-29",
        "url": URL, "publisher": "試験の小学校(作り物)", "source_class": "official", "basis": "page"}
OTHER_SUBJECT = {"subject": "autumn_leaves", "name": PLACE, "city": "印西市", "prefecture": "千葉県",
                 "state": "白鳥の郷のそばのモミジが見頃", "state_date": "2026-11-30",
                 "url": URL + "/momiji", "publisher": "試験の小学校(作り物)", "source_class": "official", "basis": "page"}
NOT_CANDIDATE = {"subject": "birds", "name": "試験の白鳥の沼(作り物)", "city": "印西市", "prefecture": "千葉県",
                 "state": "白鳥が12羽", "state_date": "2026-11-30",
                 "url": URL + "/numa", "publisher": "試験の小学校(作り物)", "source_class": "official", "basis": "page"}

_ORIG = GB.cfg


def _on():
    c = copy.deepcopy(_ORIG())
    c["official_hosts"] = list(c.get("official_hosts") or []) + [HOST]
    return c


def _off():
    c = _on()
    c["current_status"]["candidate_current"]["enabled"] = False
    return c


def _strip(doc, tmp):
    d = dict(doc)
    d.pop("generator", None)
    return re.sub(re.escape(json.dumps(tmp)[1:-1]), "T", json.dumps(d, sort_keys=True, ensure_ascii=False, default=str))


class _Env:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ikimono-cand-current-")
        self.env = mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": self.tmp.name})

    def __enter__(self):
        GB._HOSTS = None
        self.env.start()
        return self

    def __exit__(self, *a):
        self.env.stop()
        GB._HOSTS = None
        self.tmp.cleanup()


class CandidateCurrent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = _Env().__enter__()
        with mock.patch.object(GB, "cfg", _on):
            cls.empty = GB.build(Q, now=NOW)                        # 記録が無いとき
            cls.rec = O.record([SWAN, OTHER_SUBJECT, NOT_CANDIDATE], now=NOW - timedelta(hours=1))
            cls.doc = GB.build(Q, now=NOW)
            GB.save(cls.doc)
            cls.md = GB.render_md(cls.doc)
        GB._HOSTS = None

    @classmethod
    def tearDownClass(cls):
        cls.box.__exit__()

    def fact(self, doc=None):
        return [f for f in (doc or self.doc)["facts"] if f["kind"] == "current"]

    def test_route_is_species_dated(self):
        self.assertEqual(self.doc["route"], "species_dated")
        self.assertIn(PLACE, [r["name"] for r in self.doc["candidates"]])

    def test_records_written(self):
        self.assertEqual(self.rec["written"], 3, self.rec)

    def test_candidate_current_in_facts(self):
        rows = [f for f in self.fact() if f.get("place") == PLACE and f.get("url") == URL]
        self.assertEqual(len(rows), 1, self.fact())
        f = rows[0]
        self.assertEqual(f["observed"], "2026-11-29")
        self.assertIn("86羽", f["content"])
        self.assertIn("11/29時点", f["content"].replace("11月29日", "11/29"))
        self.assertIn(f["id"], self.md)
        self.assertNotIn("今年の現況の記録がある候補がない", self.doc["missing"])

    def test_no_stage_from_count(self):
        """羽数から段階を推測しない(状態の文は原文のまま・段階の語を足さない)。"""
        f = next(f for f in self.fact() if f.get("url") == URL)
        self.assertEqual((f.get("fields") or {}).get("state"), SWAN["state"])
        for w in ("見頃", "見ごろ", "最盛", "ピーク", "飛来のピーク", "多い時期"):
            self.assertNotIn(w, f["content"])

    def test_other_subject_not_in_facts(self):
        self.assertFalse([f for f in self.doc["facts"] if f.get("url") == OTHER_SUBJECT["url"]])
        self.assertFalse([f for f in self.doc["facts"] if "モミジ" in f["content"]])

    def test_not_candidate_not_in_facts(self):
        self.assertFalse([f for f in self.doc["facts"] if f.get("url") == NOT_CANDIDATE["url"]])
        self.assertNotIn(NOT_CANDIDATE["name"], [r["name"] for r in self.doc["candidates"]])

    def test_candidates_unchanged(self):
        """候補は足さず、候補の中身(区分・順位)も変えない。"""
        self.assertEqual(self.doc["candidates"], self.empty["candidates"])

    def test_empty_same_as_off(self):
        """記録が無いときは、今までと同じ資料。"""
        with _Env() as e, mock.patch.object(GB, "cfg", _off):
            off = GB.build(Q, now=NOW)
            tmp_off = e.tmp.name
        with _Env() as e, mock.patch.object(GB, "cfg", _on):
            on = GB.build(Q, now=NOW)
            tmp_on = e.tmp.name
        self.assertEqual(_strip(on, tmp_on), _strip(off, tmp_off))
        self.assertIn("今年の現況の記録がある候補がない", on["missing"])

    def test_verify_passes_count_and_date(self):
        f = next(f for f in self.fact() if f.get("url") == URL)
        text = (f"今週末(12/5・12/6)は、例年なら関東の白鳥の名所で白鳥が見られる時期です。\n\n"
                f"- **{PLACE}**(千葉県印西市・横浜から直線で約63km): 11月29日時点で、掲示板には23日の86羽が今のところの最大飛来数と示されていました。[{f['id']}]\n\n"
                "白鳥には近づかず、餌を与えないようにしましょう。\n\n"
                f"[場所]\n記録: {PLACE}\n知識: なし\n")
        with mock.patch.object(GB, "cfg", _on):
            errs = GV.check(text, self.doc)
        self.assertTrue(errs["ok"], errs["errors"])


class CandidateCurrentUnit(unittest.TestCase):
    """add_candidate_facts の絞り込み(資料の候補・聞かれた対象・経路)。"""

    def setUp(self):
        self.box = _Env().__enter__()
        with mock.patch.object(GB, "cfg", _on):
            O.record([SWAN, OTHER_SUBJECT, NOT_CANDIDATE], now=NOW - timedelta(hours=1))

    def tearDown(self):
        self.box.__exit__()

    def run_it(self, cond, cands):
        c = _on()
        F = GB._Facts(c, set())
        with mock.patch.object(GB, "cfg", _on):
            CS.add_candidate_facts(F, Q, cond, cands, NOW, None, c)
        return F.rows

    def cond(self, **kw):
        return {"route": "species_dated", "subjects": ["birds"], "periods": [["2026-12-05", "2026-12-06"]], **kw}

    def test_only_candidates(self):
        rows = self.run_it(self.cond(), [{"name": PLACE}])
        self.assertEqual([r["url"] for r in rows], [URL])

    def test_no_candidates(self):
        self.assertEqual(self.run_it(self.cond(), []), [])

    def test_subject_must_match(self):
        """同じ名所でも、聞かれた対象と別の対象の記録は入れない(野鳥を聞いたら紅葉の記録は入らない・花を聞いたら野鳥の記録は入らない)。"""
        self.assertNotIn(OTHER_SUBJECT["url"], [r["url"] for r in self.run_it(self.cond(), [{"name": PLACE}])])
        self.assertEqual(self.run_it(self.cond(subjects=["flowers"]), [{"name": PLACE}]), [])

    def test_no_subject_does_nothing(self):
        self.assertEqual(self.run_it(self.cond(subjects=[]), [{"name": PLACE}]), [])

    def test_other_route_does_nothing(self):
        self.assertEqual(self.run_it(self.cond(route="knowledge"), [{"name": PLACE}]), [])

    def test_cands_not_changed(self):
        cands = [{"name": PLACE, "basis": "species"}]
        self.run_it(self.cond(), cands)
        self.assertEqual(cands, [{"name": PLACE, "basis": "species"}])


if __name__ == "__main__":
    unittest.main()
