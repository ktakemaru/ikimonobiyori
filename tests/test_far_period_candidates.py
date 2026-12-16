"""日付つきの種の質問の地域の組と、先の期間で時期を過ぎた紅葉を下げること(2026-12-16 夜)。通信なし。"""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB

NOW = datetime(2026, 12, 16, 22, 0, tzinfo=timezone(timedelta(hours=9)))


class SpeciesDatedGroup(unittest.TestCase):
    def test_group_is_filled(self):
        with tempfile.TemporaryDirectory() as t:
            doc = GB.build("2月の週末、梅を見たい", now=NOW, env={"IKIMONOBIYORI_DATA_DIR": t})
        rows = [r for r in doc["candidates"] if r.get("basis") == "species" and r.get("prefecture")]
        self.assertTrue(rows)
        for r in rows:
            self.assertEqual(r["group"], GB._group_of(r["prefecture"], GB.cfg()), r["name"])


if __name__ == "__main__":
    unittest.main()
