"""指示書 biyori-followup-instructions-20261226: 週末のおすすめの続きの直し。通信しない。合成データ・一時フォルダだけ。"""
import tempfile
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_brief as GB, guide_verify as GV
import test_stage75_guide as G75

NL = "\n"


def current(fid, place, state, norm, day="2026-11-09"):
    """資料の現況の事実と同じ作り方(_Facts.add): 状態の値は、文と fields から読む。"""
    row = G75.fact(fid, "current", f"{place}: {state}({int(day[5:7])}/{int(day[8:])}時点、試験町観光協会)", observed=day, place=place)
    row["fields"] = {"state": state, "state_norm": norm}
    row["values"] = GB.values(row["content"] + " " + state + " " + norm)
    return row


class NegatedPeak(unittest.TestCase):
    """第1部: 「見頃前」「見頃はまだこれから」「見頃を過ぎた」を「見頃」と読まない。資料の事実と答えの文の両方。"""

    def st(self, t):
        return GB.values(t)["states"]

    def test_the_words_are_read_with_their_own_meaning(self):
        for t in ("見頃前", "見ごろ前です", "見頃はまだこれから", "見頃はこれからです", "見頃はまだ先です", "これから見頃を迎えます"):
            self.assertEqual(self.st(t), ["見頃前"], t)
        for t in ("見頃過ぎ", "見頃を過ぎました", "見頃は過ぎ、赤い木はまばら", "見頃は終わりました", "見頃は終わりです", "見頃は終了しました", "見ごろ終了", "見頃のピークをほぼ過ぎています"):
            self.assertEqual(self.st(t), ["見頃過ぎ"], t)

    def test_still_in_peak_stays_peak(self):
        for t in ("見頃です", "まだ見頃が続いています", "見頃を迎えています", "例年の見頃の終わりに近い時期", "見頃を終えそう", "見頃はこれからも続きます", "見頃前線", "見頃は先週からです"):
            self.assertIn("見頃", self.st(t), t)
            self.assertFalse({"見頃前", "見頃過ぎ"} & set(self.st(t)), t)

    def test_leaf_and_bird_words_do_not_change(self):
        for t, want in (("色づき始め", ["色づき", "色づき始め"]), ("落葉", ["落葉"]), ("全体的に見頃終盤に入っています", ["終盤", "見頃", "見頃終盤"]), ("もみじは終盤", ["終盤"]),
                        ("まもなく見頃", ["見頃"]), ("白鳥の飛来数 278羽", ["飛来"]), ("色付き", ["色づき"])):
            self.assertEqual(self.st(t), want, t)

    def errors(self, line, *facts):
        b = G75.brief()
        b["facts"] += facts
        b["candidates"].append({"rank": 2, "name": "試験の岬", "chosen": True})
        d = "今週末のおすすめです。" + NL + NL + "- **試験の岬**(試験県) — " + line + NL + NL + "[場所]" + NL + "記録: 試験の岬" + NL + "知識: なし" + NL
        with tempfile.TemporaryDirectory() as tmp:
            return {e["code"] for e in GV.check(d, b, env={"IKIMONOBIYORI_DATA_DIR": tmp})["errors"]} & {"state_mismatch", "place_line_state_missing"}

    BLOOM = current("F101", "試験の岬", "全体的に3分咲き。場所によっては5分咲きのところもあり", "見頃前")

    def test_the_written_bloom_passes(self):
        for line in ("11/9時点で全体的に3分咲き、場所によっては5分咲きのところもあります。[F101]", "11/9時点で全体的に3分咲きです。[F101]",
                     "見頃はまだこれからで、11/9時点で全体的に3分咲きです。[F101]", "11/9時点で、見頃はこれからです。[F101]"):
            self.assertEqual(self.errors(line, self.BLOOM), set(), line)

    def test_peak_from_a_bloom_record_stops(self):
        self.assertIn("state_mismatch", self.errors("11/9時点で見頃です。[F101]", self.BLOOM))
        for line in ("見頃です。[F101]", "全体的に見頃です。[F101]", "3分咲きで、見頃です。[F101]", "11/9の発表では8分咲きです。[F101]", "11/9の発表があります。[F101]"):
            self.assertIn("place_line_state_missing", self.errors(line, self.BLOOM), line)

    def test_peak_from_a_past_record_stops(self):
        for f in (current("F101", "試験の岬", "見頃は終了しました(落葉中)", "見頃過ぎ"), current("F101", "試験の岬", "もみじは全体に終盤", "見頃過ぎ")):
            self.assertIn("state_mismatch", self.errors("11/9時点で見頃です。[F101]", f))
            self.assertIn("place_line_state_missing", self.errors("見頃です。[F101]", f))
        self.assertEqual(self.errors("11/9時点で見頃は終わりました。[F101]", current("F101", "試験の岬", "見頃は終了しました", "見頃過ぎ")), set())

    def test_the_usual_season_beside_the_state_is_not_peak_now(self):
        typ = G75.fact("F102", "typical", "試験の岬: 例年 12月下旬〜1月下旬", url="https://example.org/typ2")
        self.assertEqual(self.errors("11/9時点で3分咲きです。[F101] 見頃は例年12月下旬からです。[F102]", self.BLOOM, typ), set())
        self.assertEqual(self.errors("11/9時点で3分咲きで、これから見頃に向かう見込みです。[F101]", self.BLOOM), set())


if __name__ == "__main__":
    unittest.main()
