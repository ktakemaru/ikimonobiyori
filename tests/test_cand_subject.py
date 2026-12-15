"""資料の候補の対象(candidates[].subject)が、種の名所・例年の目安の候補でも空にならない(2026-12-16 第1部 1-2)。
「白鳥を見に行きたい」で、種の名所から入った長嶺大池の行が「[・今年の現況あり・…]」(対象が空)になっていた。
種の名所の候補は、名所の材料の対象(カタログの flowers・birds・wintering_birds)を表(town_candidates.subject_of)で
autumn_leaves・flowers・birds にそろえて入れる。表にない語は None のまま(推測で埋めない)。
通信しない。一時のデータ置き場にだけ書く(記録は空。名所はリポジトリのカタログから)。"""
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 16, 10, 0, tzinfo=JST)
SUBJECTS = ("autumn_leaves", "flowers", "birds")


class _Env:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ikimono-cand-subject-")
        self.env = mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": self.tmp.name})

    def __enter__(self):
        GB._HOSTS = None
        self.env.start()
        return self

    def __exit__(self, *a):
        self.env.stop()
        GB._HOSTS = None
        self.tmp.cleanup()


class CandSubjectTable(unittest.TestCase):
    def test_catalog_subjects(self):
        c = GB.cfg()
        self.assertEqual(GB._cand_subject("wintering_birds", c), "birds")
        self.assertEqual(GB._cand_subject("birds", c), "birds")
        self.assertEqual(GB._cand_subject("flowers", c), "flowers")
        self.assertEqual(GB._cand_subject("冬鳥", c), "birds")

    def test_unknown_stays_none(self):
        c = GB.cfg()
        self.assertIsNone(GB._cand_subject(None, c))
        self.assertIsNone(GB._cand_subject("", c))
        self.assertIsNone(GB._cand_subject("試験の語(作り物)", c))


class CandSubjectBrief(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = _Env().__enter__()
        cls.swan = GB.build("白鳥を見に行きたい", now=NOW)
        cls.ume = GB.build("梅の名所を教えて", now=NOW)
        cls.swan_md = GB.render_md(cls.swan)

    @classmethod
    def tearDownClass(cls):
        cls.box.__exit__()

    def species(self, doc):
        return [r for r in doc["candidates"] if r.get("basis") == "species"]

    def test_swan_species_are_birds(self):
        rows = self.species(self.swan)
        self.assertTrue(rows)
        self.assertEqual({r["subject"] for r in rows}, {"birds"})

    def test_ume_species_are_flowers(self):
        rows = self.species(self.ume)
        self.assertTrue(rows)
        self.assertEqual({r["subject"] for r in rows}, {"flowers"})

    def test_no_empty_subject(self):
        for doc in (self.swan, self.ume):
            empty = [r["name"] for r in doc["candidates"] if r.get("subject") not in SUBJECTS]
            self.assertEqual(empty, [], doc["question"] if "question" in doc else "")

    def test_md_has_no_empty_tag(self):
        self.assertNotIn("- [・", self.swan_md)


if __name__ == "__main__":
    unittest.main()
