"""2026-12-16(指示書 birds-followup §3。本人の決定 4 番): 数を書くときは何の数かを添える。通信しない。
状態が数だけ(「8羽」「40種」)の記録は、記録したうえで警告を 1 行出す(止めない)。何の数かが書いてあれば警告しない。"""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import observations as O


def rec(state):
    return {"subject": "birds", "name": "試験の池", "city": "試験市", "prefecture": "東京都", "kind": "白鳥", "state": state,
            "state_date": "2026-12-10", "url": "https://city.example.jp/hakucho", "publisher": "試験市", "source_class": "official", "basis": "page"}


class CountOnlyWarning(unittest.TestCase):
    def test_number_only_states_warn(self):
        for st in ("8羽", "最大230羽", "40種", "約1,200羽"):
            w = O.count_only_warning([rec(st)])
            self.assertIsNotNone(w, st)
            self.assertIn(st, w)

    def test_states_saying_what_is_counted_do_not_warn(self):
        for st in ("白鳥の飛来数 8羽", "確認した種数 40種", "白鳥の飛来数 最大230羽", "見頃", "飛来を確認"):
            self.assertIsNone(O.count_only_warning([rec(st)]), st)

    def test_record_is_written_with_the_warning(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "reads.json"
            p.write_text(json.dumps([rec("8羽")], ensure_ascii=False), encoding="utf-8")
            old = os.environ.get("IKIMONOBIYORI_DATA_DIR")
            os.environ["IKIMONOBIYORI_DATA_DIR"] = t
            try:
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    rc = O.main(["record", "--batch", str(p)])
            finally:
                if old is None:
                    os.environ.pop("IKIMONOBIYORI_DATA_DIR", None)
                else:
                    os.environ["IKIMONOBIYORI_DATA_DIR"] = old
            self.assertEqual(rc, 0)                                         # 止めない
            doc = json.loads(out.getvalue())
            self.assertEqual(doc["written"], 1)
            self.assertIn("何の数か", err.getvalue())
            self.assertTrue(doc["warnings"])


if __name__ == "__main__":
    unittest.main()
