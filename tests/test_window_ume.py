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


class SogaWindow(unittest.TestCase):
    """§3: 曽我梅林の例年の時期(神奈川県 県西地域県政総合センターのパンフレット「曽我梅林の梅（1月下旬～3月上旬）」)。
    偕楽園は県の資料が 404 で読めず、記録していない。"""

    def test_soga_window(self):
        ws = flowers()["曽我梅林"]["flower_windows"]
        self.assertEqual([(w["kind"], w["start"], w["end"]) for w in ws], [("梅", "01-21", "03-10")])
        self.assertEqual(ws[0]["source_class"], "secondary")          # 承認済みの通信先の外(カタログの監査の決まり)

    def test_kairakuen_has_no_window(self):
        # 2026-12-14(指示書 ume-places §6。本人の決定 7 番): 県の資料は 404 で記録しなかったが、水戸観光コンベンション協会のページの
        # 品種ごとの開花の目安をつないだ窓を記録した。以前は窓が無いことを見ていた(名前は残し、中身を今の記録に合わせた)
        ws = flowers()["偕楽園"]["flower_windows"]
        self.assertEqual([(w["kind"], w["start"], w["end"], w["publisher"]) for w in ws], [("梅", "01-11", "03-31", "水戸観光コンベンション協会")])
        self.assertNotIn("ibaraki.jp", ws[0]["source_url"])

    def test_soga_publisher_is_not_parkranger(self):
        """県のホストの台帳の最初の行(パークレンジャー紅葉記録)の名前にしない。窓に書いた発行元を出す。"""
        text = answer("梅の名所を教えて", datetime(2026, 12, 14, 7, tzinfo=JST))
        line = next(l for l in text.splitlines()[text.splitlines().index(next(l for l in text.splitlines() if "**曽我梅林**" in l)):] if "例年の時期" in l)
        self.assertIn("1月下旬〜3月上旬", line)
        self.assertIn("県西地域県政総合センター", line)
        self.assertNotIn("パークレンジャー", text)


if __name__ == "__main__":
    unittest.main()
