"""山の、今も有効な公式の通行止めの案内だけを返す入口(guide mountain-notices。2026-12-27。ビヨリコンシェルの山だけの質問用)。合成データ(通信しない)。"""
import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import observations as O

NOW = datetime(2026, 12, 27, 9, 0, tzinfo=timezone(timedelta(hours=9)))
TEXT = "2号路北側は倒木のため通行止め"


class MountainNotices(unittest.TestCase):
    def setUp(self):
        old = os.environ["IKIMONOBIYORI_DATA_DIR"]
        self.dir = tempfile.mkdtemp(prefix="ikimono-mnotice-")
        os.environ["IKIMONOBIYORI_DATA_DIR"] = self.dir
        self.addCleanup(os.environ.__setitem__, "IKIMONOBIYORI_DATA_DIR", old)

    def record(self, *rows):
        O.record([{"subject": "flowers", "name": "高尾山", "url": "https://takaovc.ces-net.jp/", "publisher": "試験のビジターセンター",
                   "source_class": "official", "basis": "page", **r} for r in rows], now=NOW - timedelta(minutes=5))

    def test_the_active_notice_with_its_date_and_mountain(self):
        self.record({"notice": TEXT, "state_date": "2026-12-22"})
        d = GB.mountain_notices(NOW)
        self.assertEqual(d["schema"], "ikimono-mountain-notices/1")
        (f,) = d["facts"]
        self.assertEqual((f["kind"], f["place"], f["observed"], f["fields"]["must_attach"]), ("safety", "高尾山", "2026-12-22", True))
        self.assertIn(TEXT, f["content"])
        self.assertEqual(d["candidates"], [{"name": "高尾山", "mountain_site_ref": "yamabiyori:m029"}])
        self.assertEqual(len(GB.mountain_notices(NOW, sites=["m029"])["facts"]), 1)
        self.assertEqual(GB.mountain_notices(NOW, sites=["m001"])["facts"], [])

    def test_other_names_of_the_same_mountain(self):
        self.record({"name": "棒ノ折山", "notice": TEXT, "state_date": "2026-12-22"},                         # sites.yaml は「棒ノ折山(棒ノ嶺)」
                    {"name": "大山寺・大山阿夫利神社下社", "notice": "参道が通行止め", "state_date": "2026-12-22"})        # 山に結びついた名所の名前
        d = GB.mountain_notices(NOW)
        refs = GB._place_index()["mountains"]
        self.assertEqual({x["name"]: x["mountain_site_ref"] for x in d["candidates"]}, {n: refs[n] for n in ("棒ノ折山(棒ノ嶺)", "大山(伊勢原)")})
        self.assertEqual({f["place"] for f in d["facts"]}, {"棒ノ折山(棒ノ嶺)", "大山(伊勢原)"})

    def test_lifted_old_and_other_places_are_left_out(self):
        self.record({"notice": TEXT, "state_date": "2026-12-20"}, {"notice": "2号路の通行止めは解除されました", "state_date": "2026-12-25"})
        self.assertEqual(GB.mountain_notices(NOW)["facts"], [])
        self.record({"name": "くりはま花の国", "notice": "園路が通行止め", "state_date": "2026-12-25"})
        self.assertEqual(GB.mountain_notices(NOW), {"schema": "ikimono-mountain-notices/1", "now": NOW.isoformat(), "facts": [], "candidates": []})

    def test_an_old_notice_is_left_out(self):
        self.record({"notice": TEXT, "state_date": "2026-10-01"})
        self.assertEqual(GB.mountain_notices(NOW)["facts"], [])

    def test_the_command_prints_json_and_writes_nothing(self):
        self.record({"notice": TEXT, "state_date": "2026-12-22"})
        shot = lambda: {str(p): p.read_bytes() for p in Path(self.dir).rglob("*") if p.is_file()}      # noqa: E731
        before, out = shot(), io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(guide.main(["mountain-notices", "--now", NOW.isoformat(), "--json"]), 0)
        self.assertEqual(len(json.loads(out.getvalue())["facts"]), 1)
        self.assertEqual(shot(), before)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(guide.main(["mountain-notices", "--now", "2026-12-27T09:00:00"]), 2)      # オフセットの無い時刻


if __name__ == "__main__":
    unittest.main()
