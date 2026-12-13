"""指示書 followup(本人の決定 2026-12-13)。合成データと手元のカタログ(通信しない)。

§1 ほかの出典の時期にかかる月は「時期の外」と決めず「時期は未確認」にする(一般の決まり。シロハラだけの例外にしない)
§2 例年の時期を「期間(窓)のリスト」で持てる(春と秋の渡り・二度咲き)。今の 1 つの期間の記録はそのまま 1 つの窓として読む"""
import unittest
from datetime import date

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide, guide_page


def months(entry):
    return "".join({"now": "o", "out": "x", "unknown": "?"}[guide_page.season_state(entry, m)] for m in range(1, 13))


def kind(season):
    return {"scope": "kind", "name": "試験の鳥", "season": {"shown": True, "text": "冬の鳥", **season}}


class OtherSourceMonths(unittest.TestCase):
    """§1: 採った時期の窓の外でも、ほかの出どころの窓にかかる月は「時期は未確認」。"""

    def test_other_window_month_is_unknown(self):
        e = kind({"window": {"start": "11-01", "end": "03-31"}, "other_windows": [{"start": "10-01", "end": "11-30"}]})
        self.assertEqual(months(e), "ooo" + "x" * 6 + "?" + "oo")

    def test_without_other_window_month_is_out(self):
        e = kind({"window": {"start": "11-01", "end": "03-31"}})
        self.assertEqual(months(e), "ooo" + "x" * 7 + "oo")

    def test_committed_shirohara(self):
        e = {x["name"]: x for x in guide.committed_entries(catalog_only=True) if x.get("scope") == "kind"}["シロハラ"]
        self.assertEqual(guide_page.season_state(e, 10), "unknown")
        for m in (12, 1, 2, 3):
            self.assertEqual(guide_page.season_state(e, m), "now", m)
        for m in range(4, 10):
            self.assertEqual(guide_page.season_state(e, m), "out", m)
        self.assertIn({"start": "10-01", "end": "11-30"}, e["season"]["other_windows"])

    def test_other_windows_only_on_kind_entries(self):
        """名所(場所のある項目)には other_windows を書かない(野鳥の欄分けは種類の説明だけが使う)。"""
        for e in guide.committed_entries(catalog_only=True):
            if e.get("scope") != "kind":
                self.assertNotIn("other_windows", e.get("season") or {}, e["name"])


class WindowList(unittest.TestCase):
    """§2: 窓のリスト。"""

    def test_record_periods_to_windows(self):
        se = {"text": "旅鳥。春は4〜5月、秋は9〜10月", "from": "4月", "to": "5月",
              "periods": [{"from": "4月", "to": "5月"}, {"from": "9月", "to": "10月"}]}
        self.assertEqual(guide.season_windows(se), [("04-01", "05-31"), ("09-01", "10-31")])

    def test_single_period_record_is_one_window(self):
        se = {"text": "冬", "from": "12月", "to": "2月"}
        self.assertEqual(guide.season_windows(se), [guide.season_window(se)])

    def test_two_windows_now_and_between_out(self):
        e = kind({"text": "旅鳥。春は4・5月、秋は8月から10月", "window": {"start": "04-01", "end": "05-31"},
                  "windows": [{"start": "04-01", "end": "05-31"}, {"start": "08-01", "end": "10-31"}]})
        self.assertEqual(months(e), "xxx" + "oo" + "xx" + "ooo" + "xx")

    def test_second_period_text_not_open_ended_when_two_windows(self):
        """「春と秋」の文でも、窓が 2 つあれば窓の外を「時期の外」と決めてよい。窓が 1 つなら今までどおり未確認。"""
        two = kind({"text": "春と秋の渡り", "window": {"start": "04-01", "end": "05-31"},
                    "windows": [{"start": "04-01", "end": "05-31"}, {"start": "08-01", "end": "09-30"}]})
        one = kind({"text": "春と秋の渡り(秋は9月ごろ)", "window": {"start": "09-01", "end": "09-30"}})
        self.assertEqual(guide_page.season_state(two, 7), "out")
        self.assertEqual(guide_page.season_state(one, 7), "unknown")

    def test_arrival_text_with_two_windows_not_open_ended(self):
        """「…秋は9〜10月に渡ってくる」(渡来の語)でも、窓が 2 つあれば窓の間の月は「時期の外」(千葉県のチュウシャクシギの形)。"""
        e = kind({"text": "旅鳥。春は4〜5月、秋は9〜10月に渡ってくる", "window": {"start": "04-01", "end": "05-31"},
                  "windows": [{"start": "04-01", "end": "05-31"}, {"start": "09-01", "end": "10-31"}]})
        self.assertEqual(months(e), "xxx" + "oo" + "xxx" + "oo" + "xx")
        one = kind({"text": "10月に渡ってくる", "window": {"start": "10-01", "end": "10-31"}})
        self.assertEqual(guide_page.season_state(one, 7), "unknown")         # 窓が 1 つの渡来の文は今までどおり

    def test_card_records_keep_card_date(self):
        """知識カードから写した記録は、カードの確認日を読んだ日にし、読み直していないことを書く。"""
        import json
        rows = [json.loads(x) for x in open(guide.GUIDE_DIR / "records.jsonl", encoding="utf-8")]
        got = [r for r in rows if "followup §2" in (r.get("note") or "")]
        self.assertEqual(len(got), 6)
        for r in got:
            self.assertTrue(r["read_at"].startswith("2026-11-11"), r["name"])
            self.assertIn("読み直していない", r["read_at_note"])

    def test_days_until_next_picks_nearest_window(self):
        ws = [("04-01", "05-31"), ("09-01", "10-31")]
        self.assertEqual(guide.days_until_next(date(2026, 8, 25), ws), 7)
        self.assertEqual(guide.days_until_next(date(2026, 4, 10), ws), 0)
        self.assertEqual(guide.catalog_windows({"window": {"start": "04-01", "end": "05-31"}}), [("04-01", "05-31")])

    def test_validate_periods(self):
        p = guide.load_policy()
        base = {"scope": "kind", "theme": "野鳥", "name": "試験の鳥", "url": "https://example.org/a"}
        ok = {**base, "season": {"text": "春と秋", "from": "4月", "to": "5月",
                                 "periods": [{"from": "4月", "to": "5月"}, {"from": "9月", "to": "10月"}]}}
        self.assertEqual(guide.validate_item(ok, p), [])
        one = {**base, "season": {"text": "春", "from": "4月", "to": "5月", "periods": [{"from": "4月", "to": "5月"}]}}
        self.assertTrue(guide.validate_item(one, p))
        mismatch = {**base, "season": {"text": "春と秋", "from": "3月", "to": "5月",
                                       "periods": [{"from": "4月", "to": "5月"}, {"from": "9月", "to": "10月"}]}}
        self.assertTrue(guide.validate_item(mismatch, p))

    def test_committed_fuyuzakura_two_windows(self):
        e = {x["name"]: x for x in guide.committed_entries(catalog_only=True) if x.get("scope") == "kind"}["冬桜(フユザクラ)"]
        self.assertEqual([(w["start"], w["end"]) for w in e["season"]["windows"]], [("11-01", "12-31"), ("04-01", "04-30")])
        self.assertIn("fujioka.gunma.jp", e["season"]["from_url"])
        # 2026-12-14(指示書 window-ume §1。本人の決定 7 番): 4 月の窓は藤岡市 1 件だけなので「時期は未確認」
        # (以前の期待値 "now" は、窓ごとに出どころを数えていなかったときのもの)
        self.assertEqual(guide_page.season_state(e, 4), "unknown")
        self.assertEqual(guide_page.season_state(e, 6), "out")

    def test_single_period_entries_have_no_windows(self):
        """今の 1 つの期間の項目には windows を書かない(カタログの形は変わらない)。"""
        multi = {"冬桜(フユザクラ)", "チュウシャクシギ", "オオソリハシシギ", "アオアシシギ", "オグロシギ", "メダイチドリ"}
        for e in guide.committed_entries(catalog_only=False):
            if e["name"] not in multi:
                self.assertNotIn("windows", e.get("season") or {}, e["name"])

    def test_find_recommends_in_second_window(self):
        """見つける(find)の欄分け: 2 つ目の窓の日は「おすすめ」、窓の間でも近ければ「これから」。"""
        e = {"season": {"window": {"start": "04-01", "end": "05-31"},
                        "windows": [{"start": "04-01", "end": "05-31"}, {"start": "09-01", "end": "10-31"}]}}
        ws = guide._w(e)
        self.assertTrue(any(guide.in_window("09-15", w) for w in ws))
        self.assertFalse(any(guide.in_window("07-15", w) for w in ws))


if __name__ == "__main__":
    unittest.main()
