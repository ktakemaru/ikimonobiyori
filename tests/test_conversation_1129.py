"""2026-11-28 夜の会話で見つかった直し(指示書 conversation-fixes-20261129 第1部)。通信しない。材料はすべて作り物。"""
import unittest
from datetime import date, datetime, timedelta, timezone

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import answer_plan as AP
from ikimonobiyori import answer_run as AR

JST = timezone(timedelta(hours=9))
SAT = (2026, 11, 28)          # 土曜
SUN = (2026, 11, 29)          # 日曜


def at(ymd, h, m=0):
    return datetime(*ymd, h, m, tzinfo=JST)


class TodayCutoff(unittest.TestCase):
    """1-3(決まり 4): 日付のない質問で、答える時刻が 16:00(仮の値)以降なら「今日」を候補にせず明日から数える。"""
    Q = "神奈川県で鳥や花が見られるところを教えて"

    def test_cutoff_is_in_the_policy(self):
        self.assertEqual(AP.today_cutoff(), (16, 0))
        v = AP.load_policy()["dates_default"]["today_cutoff"]
        self.assertTrue(v["provisional"])

    def test_saturday_1559_keeps_today(self):
        g = AP.default_periods(self.Q, at(SAT, 15, 59))
        self.assertTrue(g["defaulted"])
        self.assertEqual(g["periods"], [[date(2026, 11, 28), date(2026, 11, 29)]])

    def test_saturday_1600_starts_tomorrow(self):
        g = AP.default_periods(self.Q, at(SAT, 16, 0))
        self.assertEqual(g["periods"], [[date(2026, 11, 29)]])

    def test_saturday_2330_starts_tomorrow(self):
        periods, defaulted = AR.resolve_dates(self.Q, at(SAT, 23, 30))
        self.assertTrue(defaulted)
        self.assertEqual(periods, [[date(2026, 11, 29)]])
        self.assertNotIn(date(2026, 11, 28), [d for p in periods for d in p])

    def test_sunday_evening_goes_to_next_weekend(self):
        g = AP.default_periods(self.Q, at(SUN, 16, 0))
        self.assertEqual(g["periods"], [[date(2026, 12, 5), date(2026, 12, 6)]])
        self.assertEqual(AP.default_periods(self.Q, at(SUN, 15, 59))["periods"], [[date(2026, 11, 29)]])

    def test_weekday_evening_unchanged(self):
        wed = (2026, 11, 25)
        self.assertEqual(AP.default_periods(self.Q, at(wed, 23, 30))["periods"], AP.default_periods(self.Q, at(wed, 9, 0))["periods"])

    def test_dated_questions_unchanged(self):
        # 日にちを言われた質問(「今日」「今週末」)は今までどおり
        self.assertEqual(AR.resolve_dates("今日の紅葉", at(SAT, 23, 30))[0], [[date(2026, 11, 28)]])
        self.assertEqual(AR.resolve_dates("今週末の紅葉", at(SAT, 23, 30))[0], [[date(2026, 11, 28), date(2026, 11, 29)]])
        self.assertEqual(AR.resolve_dates("明日のおすすめ", at(SAT, 23, 30))[0], [[date(2026, 11, 29)]])

    def test_plan_words_two_weekends_from_tomorrow(self):
        g = AP.default_periods("紅葉のおすすめを探しています", at(SAT, 23, 30))
        self.assertEqual(g["periods"], [[date(2026, 11, 29)], [date(2026, 12, 5), date(2026, 12, 6)]])


class WeatherLine(unittest.TestCase):
    """1-4: 「天気はヤマビヨリで確かめてください」は、ヤマビヨリの山と結びつく候補があるときだけ。文は「山の天気は…」。"""

    def setUp(self):
        from ikimonobiyori import guide_brief as GB
        self.c = GB.cfg()

    def test_line_text(self):
        self.assertEqual(self.c["weather_line"]["line"], "山の天気はヤマビヨリで確かめてください。")

    def test_parks_only_no_line(self):
        from ikimonobiyori import guide_verify as GV
        brief = {"route": "plan", "candidates": [{"name": "試験の庭園", "mountain_site_ref": None}, {"name": "試験の公園"}]}
        self.assertIsNone(GV.weather_line(brief, "試験の庭園と試験の公園が候補です。", self.c))

    def test_takao_gets_line(self):
        from ikimonobiyori import guide_verify as GV
        brief = {"route": "plan", "candidates": [{"name": "試験の庭園"}, {"name": "高尾山", "mountain_site_ref": "yamabiyori:m029"}]}
        self.assertEqual(GV.weather_line(brief, "高尾山の紅葉が見頃です。", self.c), "山の天気はヤマビヨリで確かめてください。")

    def test_mountain_by_sites_name_and_species_site(self):
        from ikimonobiyori import guide_verify as GV
        # 候補の名前が長くても、山の名前(sites.yaml の「大山(伊勢原)」の括弧の前)で本文に出れば付く
        b1 = {"route": "plan", "candidates": [{"name": "大山寺・大山阿夫利神社下社", "mountain_site_ref": "yamabiyori:m027"}]}
        self.assertEqual(GV.weather_line(b1, "大山のケーブルカーの駅の近くです。", self.c), self.c["weather_line"]["line"])
        b2 = {"route": "season_place", "candidates": [{"name": "試験の高原", "mountain_site": "試験山"}]}
        self.assertEqual(GV.weather_line(b2, "試験の高原は例年の時期です。", self.c), self.c["weather_line"]["line"])

    def test_mountain_candidate_not_in_answer(self):
        from ikimonobiyori import guide_verify as GV
        # 仮の形(require_named): 山の候補が資料にあっても、答えが公園だけなら付けない
        brief = {"route": "plan", "candidates": [{"name": "試験の公園"}, {"name": "高尾山", "mountain_site_ref": "yamabiyori:m029"}]}
        self.assertIsNone(GV.weather_line(brief, "試験の公園が候補です。", self.c))
        loose = dict(self.c, weather_line=dict(self.c["weather_line"], require_named=False))
        self.assertEqual(GV.weather_line(brief, "試験の公園が候補です。", loose), self.c["weather_line"]["line"])


class PlacementAndDistance(unittest.TestCase):
    """1-6・1-8: 知識の説明の置き場所と、距離の起点の決まりが資料の決まりに入る。起点つきの距離は照合を通る。"""

    def test_rules_in_brief(self):
        from ikimonobiyori import guide_brief as GB
        rules = " ".join(GB.cfg()["rules"])
        self.assertIn("おすすめの直後に置かない", rules)
        self.assertIn("「横浜から直線で約6km」", rules)

    def test_origin_distance_passes(self):
        from ikimonobiyori import guide_brief as GB
        from ikimonobiyori import guide_verify as GV
        c = GB.cfg()
        brief = {"candidates": [{"name": "試験の庭園", "distance_text": "直線で約6km"}]}
        sents = GV.sentences("試験の庭園(横浜から直線で約6km)と、試験の公園(直線で約22km)が候補です。", c)
        self.assertEqual(GV.distance_errors(sents, brief, c), [])


class SourcesLine(unittest.TestCase):
    """1-7: 同じ発行元は 1 回だけ。知識カードの出典は「知識の出典:」の行に分けて最後に置く。「ほか○件」に入るのは知識の出典だけ。"""

    def setUp(self):
        from ikimonobiyori import guide_brief as GB
        self.c = GB.cfg()

    def _fact(self, i, url, src, observed=None, kind="current"):
        return {"id": i, "kind": kind, "url": url, "source": src, "source_class": "official", "observed": observed,
                "read_at": "2026-11-28T09:00:00+09:00", "content": "作り物"}

    def test_same_publisher_once(self):
        from ikimonobiyori import guide_verify as GV
        from unittest import mock
        cited = [self._fact("F001", "https://garden-test.example.jp/news/1/", "公益財団法人試験の庭園保勝会(作り物)", "2026-11-28"),
                 self._fact("F002", "https://garden-test.example.jp/", "試験の庭園(作り物)", kind="facility")]
        with mock.patch.object(GV, "_ledger_name", lambda u: "公益財団法人試験の庭園保勝会(作り物)" if u and "garden-test" in u else None):
            line = GV.short_sources(cited, self.c)
        self.assertEqual(line.count("試験の庭園"), 1, line)
        self.assertIn("公益財団法人試験の庭園保勝会(作り物)(11/28時点)", line)

    def test_cards_in_their_own_last_line_and_facts_never_folded(self):
        from ikimonobiyori import guide_verify as GV
        cited = [{"id": "K001", "kind": "card", "url": "https://card-test.example.jp/", "source": "試験の省(作り物)", "checked_on": "2026-11-11"},
                 {"id": "K002", "kind": "card", "url": "https://card2-test.example.jp/", "source": "試験の河川事務所(作り物)", "checked_on": "2026-11-11"}]
        cited += [self._fact(f"F{i:03d}", f"https://f{i}-test.example.jp/", f"試験の園{i}(作り物)", "2026-11-2" + str(i % 9)) for i in range(1, 7)]
        cited.append(self._fact("F099", "https://safe-test.example.jp/", "試験の管理会社(作り物)", kind="safety"))
        line = GV.short_sources(cited, self.c)
        first, last = line.splitlines()
        self.assertTrue(first.startswith("出典: "))
        self.assertTrue(last.startswith("知識の出典: "))
        for i in range(1, 7):
            self.assertIn(f"試験の園{i}(作り物)", first)
        self.assertIn("試験の管理会社(作り物)", first)               # 日付の無い事実の発行元も省かない
        self.assertNotIn("試験の省", first)
        self.assertIn("試験の省(作り物)(11/11に確認)", last)
        self.assertIn("ほか1件", last)                                  # 省いたのは知識の出典だけ

    def test_no_cards_single_line(self):
        from ikimonobiyori import guide_verify as GV
        line = GV.short_sources([self._fact("F001", "https://f-test.example.jp/", "試験の園(作り物)", "2026-11-27")], self.c)
        self.assertEqual(line, "出典: 試験の園(作り物)(11/27時点)")


class TodayCutoffInBrief(unittest.TestCase):
    """1-3: 資料(ask brief)でも、土曜 23:30 の日付のない質問は今日を対象の日に入れず、「今日」の行も出さない。"""

    def test_brief_saturday_night(self):
        from ikimonobiyori import guide_brief as GB
        doc = GB.build("神奈川県で鳥や花が見られるところを教えて", now=at(SAT, 23, 30))
        days = [d for p in doc["dates"]["periods"] for d in p]
        self.assertTrue(doc["dates"]["defaulted_date"])
        self.assertNotIn("2026-11-28", days)
        self.assertIn("2026-11-29", days)
        self.assertEqual(GB._today_lines(doc["dates"]), [])

    def test_brief_saturday_afternoon_keeps_today(self):
        from ikimonobiyori import guide_brief as GB
        doc = GB.build("神奈川県で鳥や花が見られるところを教えて", now=at(SAT, 15, 59))
        self.assertIn("2026-11-28", [d for p in doc["dates"]["periods"] for d in p])
        self.assertEqual(len(GB._today_lines(doc["dates"])), 1)


if __name__ == "__main__":
    unittest.main()
