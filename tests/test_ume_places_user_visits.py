"""指示書 ume-places-user-visits §3(本人の決定 0・3 番 2026-12-14): 曽我梅林・湯河原梅林の本人の現地確認
(2026-11-03 にチャットで本人が述べた)を、湯島天満宮と同じ形でリポジトリの記録(ガイドの記録の origin: user)に入れた。
手元のカタログ(通信しない)で、名所の一覧の上限で落ちないこと・資料の日付の無い質問で曽我梅林が外れないことを、横浜からと東京からで確かめる。"""
import json
import pathlib
import tempfile
import unittest
from datetime import datetime, timezone, timedelta

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide
from ikimonobiyori import guide_brief as GB

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 14, 7, tzinfo=JST)
VISITED = ("曽我梅林", "湯河原梅林", "湯島天満宮")


def ume_answer(question):
    from ikimonobiyori import answer_run as AR
    with tempfile.TemporaryDirectory() as d:
        res = AR.run(question, now=NOW, workdir=pathlib.Path(d) / "w")
    return res["text"] if isinstance(res, dict) else str(res)


class CommittedRecords(unittest.TestCase):
    def test_catalog_marks_soga_and_yugawara(self):
        for name in ("曽我梅林", "湯河原梅林"):
            e = next(e for e in guide.committed_entries() if e["name"] == name and e.get("scope") == "place")
            self.assertTrue(e.get("user_visited"), name)

    def test_records_do_not_copy_the_season_of_introduction_sites(self):
        """11/3 の手元の記録にあった紹介サイト(るるぶなど)の時期は写さない(本人の現地確認の印だけ)。"""
        recs = [json.loads(x) for x in guide.RECORDS_PATH.read_text(encoding="utf-8").splitlines() if x.strip()]
        mine = [r for r in recs if r["name"] in ("曽我梅林", "湯河原梅林") and r.get("origin") == "user"]
        self.assertEqual(sorted(r["name"] for r in mine), ["曽我梅林", "湯河原梅林"])
        for r in mine:
            self.assertNotIn("season", r)
            self.assertNotIn("rurubu", r["url"])
        urls = {r["name"]: r["url"] for r in mine}
        self.assertEqual(urls["曽我梅林"], "https://www.pref.kanagawa.jp/documents/77370/10.pdf")
        self.assertEqual(urls["湯河原梅林"], "https://www.yugawara.or.jp/sightseeing/657/")


class NotDroppedByTheCap(unittest.TestCase):
    def test_ume_answer_from_yokohama(self):
        text = ume_answer("梅の名所を教えて")
        for name in VISITED:
            self.assertIn(f"**{name}**", text)

    def test_ume_answer_from_tokyo(self):
        text = ume_answer("東京から梅の名所を教えて")
        for name in VISITED:
            self.assertIn(f"**{name}**", text)


class BriefKeepsSoga(unittest.TestCase):
    """資料(新しい形)の日付の無い質問で、曽我梅林が 1 月の組から外れない(前は偕楽園に押し出されていた)。"""

    def test_from_yokohama(self):
        names = [c["name"] for c in GB.build("梅の名所を教えて", now=NOW)["candidates"]]
        for name in VISITED:
            self.assertIn(name, names)

    def test_from_tokyo(self):
        names = [c["name"] for c in GB.build("梅の名所を教えて", now=NOW, origin="東京")["candidates"]]
        for name in VISITED:
            self.assertIn(name, names)


if __name__ == "__main__":
    unittest.main()
