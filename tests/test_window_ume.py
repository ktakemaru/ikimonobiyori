"""指示書 window-ume §2・§3(本人の決定 8・3 番 2026-12-14)。手元のカタログ(通信しない)。

§2 桜山公園(冬桜)に、藤岡市のパンフレットの花ごよみ「冬桜 4月上旬〜中旬」の春の窓を足す。「冬桜はいつ」の答えで 4 月が時期の外でなくなる
§3 梅の名所の例年の時期(公的な資料の文言を確かめたものだけ)"""
import pathlib
import tempfile
import unittest
from datetime import datetime, timezone, timedelta

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import catalog as CM

JST = timezone(timedelta(hours=9))


def flowers():
    return {e["name"]: e for e in CM.load_catalog("flowers")["entries"]}


def answer(q, now):
    from ikimonobiyori import answer_run as AR
    with tempfile.TemporaryDirectory() as d:
        res = AR.run(q, now=now, workdir=pathlib.Path(d) / "w")
    return res["text"] if isinstance(res, dict) else str(res)


class SakurayamaSpring(unittest.TestCase):
    def test_spring_window_in_catalog(self):
        ws = [(w["start"], w["end"]) for w in flowers()["桜山公園"]["flower_windows"] if w["kind"] == "冬桜"]
        self.assertEqual(ws, [("11-11", "12-20"), ("04-01", "04-20")])        # 秋の窓はそのまま

    def test_april_answer_is_in_season(self):
        text = answer("冬桜はいつ見られる?", datetime(2027, 4, 8, 7, tzinfo=JST))
        self.assertIn("今は例年の時期にあたります", text)
        self.assertIn("4月上旬〜4月中旬", text)
        self.assertNotIn("今は時期の外", text)

    def test_june_answer_is_off_season(self):
        text = answer("冬桜はいつ見られる?", datetime(2027, 6, 8, 7, tzinfo=JST))
        self.assertIn("今は時期の外", text)


if __name__ == "__main__":
    unittest.main()
