"""指示書 biyori-page-unify-instructions-20261219 の 2-2: おすすめページの 2 段(今年の裏づけがある場所・例年の見頃にあたる場所)。合成データ(通信しない)。

- 段は資料(ask brief)で 1 回だけ決める(page_tiers.assign)。ページ・レーダー・コンシェルは同じ値を読む。
- 見頃を過ぎた・古くて時期の外・対象の日より前に拝観や営業が終わる場所は、どちらの段にも出さない(閉まる場所の理由は注意)。
- 上と下の段を合わせて 8 か所まで(残りは「ほかに」の 1 行)。下の段のカードと見出しには「例年の目安・今年の様子は未確認」。"""
import json
import re
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

import test_page_place_layout as PL
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import page_tiers as PT

P = PT.policy(GB.cfg())
DAY = date(2026, 12, 26)


def cand(name, subject="autumn_leaves", basis="current", outlook=None, state=None, d=None, chosen=False, rank=None, **kw):
    return {"name": name, "subject": subject, "basis": basis, "outlook": outlook, "current_state": state, "current_date": d,
            "chosen": chosen, "rank": rank, **kw}


def fact(fid, place, text, observed="2026-12-17", kind="current", source="試験の協会", url="https://example.org/x"):
    return {"id": fid, "kind": kind, "place": place, "content": f"{place}: {text}", "source": source, "url": url,
            "observed": observed, "read_at": "2026-12-18T10:00:00+09:00", "fields": {"state": text}}


class TierOf(unittest.TestCase):
    def tier(self, r, facts=()):
        return PT.tier_of(r, list(facts), DAY, P)[:2]

    def test_closed_before_the_day_is_hidden_with_the_reason(self):
        f = fact("F001", "試験寺", "境内のもみじはまだ見頃が続いています。年内の拝観は12月19日(土)まで。")
        t, why, closed = PT.tier_of(cand("試験寺", state="見頃", d="2026-12-17"), [f], DAY, P)
        self.assertEqual((t, why), ("hidden", "closed"))
        self.assertEqual(closed["until"], "2026-12-19")
        self.assertEqual(closed["fact"], "F001")

    def test_year_end_closure_does_not_hide_a_day_in_the_next_year(self):
        f = fact("F001", "試験寺", "年内の拝観は12月19日(土)まで。")
        t, _w, closed = PT.tier_of(cand("試験寺", state="見頃", d="2027-01-05"), [f], date(2027, 1, 9), P)
        self.assertIsNone(closed)
        self.assertEqual(t, "this_year")

    def test_event_end_dates_are_not_closures(self):
        for text in ("特別公開は12月6日まで。", "夜間拝観は12月10日まで。", "ライトアップは12月7日まで。", "秋の特別公開は12月14日まで",
                     "期間限定公開は12月6日まで"):
            f = fact("F001", "試験寺", text)
            self.assertEqual(self.tier(cand("試験寺", state="見頃", d="2026-12-17"), [f]), ("this_year", None), text)
        for text in ("営業は12月20日まで。", "開園は12月21日(日)まで", "拝観期間は12月14日まで"):
            f = fact("F001", "試験寺", text)
            self.assertEqual(self.tier(cand("試験寺", state="見頃", d="2026-12-17"), [f]), ("hidden", "closed"), text)

    def test_closure_after_the_day_is_not_closed(self):
        f = fact("F001", "試験寺", "拝観は12月28日まで。")
        self.assertEqual(self.tier(cand("試験寺", state="見頃", d="2026-12-17"), [f]), ("this_year", None))

    def test_past_outlook_or_state_is_hidden(self):
        self.assertEqual(self.tier(cand("a", outlook="見頃を過ぎている見込み", state="見頃", d="2026-12-17")), ("hidden", "past"))
        self.assertEqual(self.tier(cand("a", state="見頃過ぎ", d="2026-12-17")), ("hidden", "past"))
        self.assertEqual(self.tier(cand("a", state="落葉", d="2026-12-18")), ("hidden", "past"))

    def test_fresh_current_is_this_year_and_21_days_is_stale(self):
        self.assertEqual(self.tier(cand("a", state="見頃", d="2026-12-06")), ("this_year", None))        # 20 日前
        self.assertEqual(self.tier(cand("a", state="見頃", d="2026-12-05")), ("hidden", "stale"))       # 21 日前・時期が分からない
        self.assertEqual(self.tier(cand("a", state="見頃", d="2026-12-05", outlook="終盤の見込み")), ("typical", None))   # 21 日前でも例年の時期の内

    def test_stale_days_comes_from_the_config(self):
        self.assertEqual(P["stale_days"]["value"], 21)
        self.assertFalse(P["stale_days"]["provisional"])                 # 本人の決定 2026-12-20(続きの指示書 第1部)。前は仮(True)
        self.assertIn("本人の決定 2026-12-20", P["stale_days"]["source"])
        with mock.patch.dict(P, {"stale_days": {"value": 30}}):
            self.assertEqual(self.tier(cand("a", state="見頃", d="2026-12-05")), ("this_year", None))

    def test_unknown_state_counts_only_for_birds(self):
        self.assertEqual(self.tier(cand("a", subject="birds", state="状態不明", d="2026-12-16")), ("this_year", None))
        self.assertEqual(self.tier(cand("a", subject="flowers", state="状態不明", d="2026-12-16", outlook="見頃中の見込み")), ("typical", None))
        self.assertEqual(self.tier(cand("a", subject="flowers", state="状態不明", d="2026-12-16")), ("hidden", "stale"))

    def test_typical_needs_an_in_season_outlook(self):
        self.assertEqual(self.tier(cand("a", basis="typical", outlook="見頃中の見込み")), ("typical", None))
        self.assertEqual(self.tier(cand("a", basis="typical", outlook="見頃に向かう見込み")), ("hidden", "unknown"))
        self.assertEqual(self.tier(cand("a", subject="birds", basis="typical", outlook="見頃に向かう見込み")), ("typical", None))
        self.assertEqual(self.tier(cand("a", basis="typical", outlook="見込みは不明")), ("hidden", "unknown"))


class Status(unittest.TestCase):
    def test_newest_current_fact_with_the_raw_text(self):
        fs = [fact("F010", "試験白鳥の郷", "白鳥の確認数 86羽", observed="2026-12-01"),
              fact("F011", "試験白鳥の郷(試験市)", "白鳥の飛来数が一気に278羽に", observed="2026-12-16"),
              fact("F012", "試験白鳥の郷(第二池)", "300羽", observed="2026-12-18")]     # 括弧が場所の一部(区・市ではない)のものは別の場所
        st = PT.status_of("試験白鳥の郷", fs)
        self.assertEqual((st["state"], st["date"], st["fact"]), ("白鳥の飛来数が一気に278羽に", "2026-12-16", "F011"))


def brief_with(cands, facts=(), periods=(("2026-12-26", "2026-12-27"),)):
    return {"dates": {"today": "2026-12-19", "periods": [list(p) for p in periods]}, "candidates": cands, "facts": list(facts)}


class Assign(unittest.TestCase):
    def test_cap_chosen_first_then_both_tiers_take_turns(self):
        cs = [cand(f"今年{i}", state="見頃", d="2026-12-18") for i in range(7)] + \
             [cand(f"例年{i}", basis="typical", outlook="見頃中の見込み", rank=i + 1) for i in range(5)] + \
             [cand("選んだ例年", basis="typical", outlook="終盤の見込み", chosen=True, rank=9)]
        b = PT.assign(brief_with(cs))
        self.assertEqual(len(b["shown"]), 8)
        self.assertEqual(b["shown"][0]["name"], "選んだ例年")
        self.assertEqual([x["tier"] for x in b["shown"][1:5]], ["this_year", "typical", "this_year", "typical"])
        self.assertEqual(len(b["more"]), 13 - 8)
        self.assertEqual(b["max_species"], 4)

    def test_closed_place_goes_to_hidden_with_a_notice_and_fields_are_written(self):
        f = fact("F114", "試験寺", "境内のもみじはまだ見頃が続いています。年内の拝観は12月19日(土)まで。")
        doc = brief_with([cand("試験寺", state="見頃", d="2026-12-17", rank=1)], [f])
        b = PT.assign(doc)
        r = doc["candidates"][0]
        self.assertEqual((r["page_tier"], r["page_tier_why"]), ("hidden", "closed"))
        self.assertNotIn("status", r)                                   # 候補の行は事実から変えない(いちばん新しい現況は節の status)
        self.assertEqual(b["status"]["試験寺"]["fact"], "F114")
        self.assertEqual(b["shown"], [])
        self.assertEqual(b["notices"], ["試験寺: 年内の拝観は12月19日(土)まで"])
        md = "\n".join(PT.md_lines(doc))
        self.assertIn("試験寺", md)
        self.assertIn("出さない", md)


class Page(PL.Base):
    """ページの下の段(合成データ。test_page_place_layout と同じ答えの文)。"""

    def save(self, text=PL.TEXT, cands=PL.CANDS, question="今週のおすすめを教えて、artifactにして", tiers=True):
        got = super().save(text=text, cands=cands, question=question)
        p = GB.brief_dir(self.env) / f"{PL.BID}.json"
        b = json.loads(p.read_text(encoding="utf-8"))
        if tiers:
            b["dates"] = {"today": "2026-12-19", "periods": [["2026-12-26", "2026-12-27"]]}
            b["candidates"] = [
                cand("試験野鳥公園", subject="birds", state="状態不明", d="2026-12-18", chosen=True, rank=1),
                cand("試験花の国", subject="flowers", state="見頃", d="2026-12-18", rank=2),
                cand("試験園", basis="typical", outlook="見頃中の見込み", rank=3),
                cand("例年の池", subject="birds", basis="typical", outlook="見頃に向かう見込み", rank=4, group="東京・神奈川",
                     prefecture="東京都", city="試験区", distance_text="直線で約9km"),
                cand("例年の森", basis="typical", outlook="終盤の見込み", rank=5),
                cand("例年の丘", basis="typical", outlook="終盤の見込み", rank=6),
                cand("例年の浜", basis="typical", outlook="終盤の見込み", rank=7),
                cand("例年の谷", basis="typical", outlook="終盤の見込み", rank=8),
                cand("閉まる寺", state="見頃", d="2026-12-17", rank=9),
            ]
            b["facts"] = [{"id": "F001", "url": "https://example.org/a"},
                          fact("F002", "閉まる寺", "年内の拝観は12月19日(土)まで。"),
                          fact("F003", "例年の森", "例年 11月下旬～12月下旬", kind="typical", observed=None, source="試験の紹介サイト")]
            b["seasonal_obs"] = [{"category": "birds", "region": "東京・神奈川", "species": ["ハシビロガモ", "マガモ", "ホシハジロ", "カワセミ", "ミサゴ"],
                                  "source": "iNaturalist の観察記録の集計"}]
            PT.assign(b)
        p.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
        return got

    def make(self, **kw):
        from ikimonobiyori import guide_answer_page as GAP
        r = GAP.make(self.save(**kw), PL.NOW, self.env, fetch=False)
        return r, Path(r["path"]).read_text(encoding="utf-8")

    def test_lower_tier_cards_badges_species_and_more_line(self):
        r, html = self.make()
        self.assertTrue(r["check"]["ok"], r["check"])
        self.assertIn("<p class=\"tier-head\">今年の裏づけがある場所</p>", html)
        lower = html.split("<h2>例年の見頃にあたる場所</h2>", 1)[1].split("<h2>", 1)[0]
        names = re.findall(r"<h3>([^<]*)</h3>", re.sub(r'<ul class="photos">.*?</ul>', "", lower, flags=re.S))
        self.assertEqual(names, ["例年の池", "例年の森"])                  # 答えの場所 6 か所 + 下の段 2 か所 = 8
        self.assertEqual(lower.count("例年の目安・今年の様子は未確認"), 1 + len(names))   # 見出しの下と、カードごと
        self.assertIn("例年見られる種: ハシビロガモ・マガモ・ホシハジロ・カワセミ", lower)   # 4 種まで
        self.assertNotIn("ミサゴ</h3>", lower)
        self.assertIn("例年の目安: 11月下旬～12月下旬(試験の紹介サイト)", lower)
        self.assertIn('<p class="more">ほかに: 例年の丘、例年の浜、例年の谷</p>', html)
        self.assertNotIn("閉まる寺</h3>", html)
        self.assertIn('class="tier-typical small"', html)

    def test_upper_tier_typical_place_has_the_badge_and_text_is_unchanged(self):
        _r, html = self.make()
        block = re.search(r'<section class="place">\s*<h3>試験園</h3>(.*?)</section>', html, re.S).group(1)
        self.assertIn("例年の目安・今年の様子は未確認", block)
        self.assertIn("12月3日時点では、園内各所で紅葉が見頃でした。", html)
        block = re.search(r'<section class="place">\s*<h3>試験野鳥公園</h3>(.*?)</section>', html, re.S).group(1)
        self.assertNotIn("例年の目安", block)

    def test_closed_place_reason_goes_under_the_caution_heading(self):
        _r, html = self.make()
        note = html.split("<h2>注意</h2>", 1)[1]
        self.assertIn("閉まる寺: 年内の拝観は12月19日(土)まで", note)
        self.assertLess(html.index("<h2>例年の見頃にあたる場所</h2>"), html.index("<h2>注意</h2>"))

    def test_card_size_is_one_switch(self):
        with mock.patch.object(PT, "policy", return_value={**PT.policy(), "typical_card": "same"}):
            _r, html = self.make()
        self.assertTrue('class="tier-typical"' in html)
        self.assertFalse("tier-typical small" in html)

    def test_lower_species_photos_are_asked_with_a_photo_theme(self):
        from ikimonobiyori import guide_answer_page as GAP
        from ikimonobiyori import guide_photos as GP
        seen = []
        with mock.patch.object(GAP, "ensure_photos", side_effect=lambda want, *a, **k: seen.extend(want) or {"ran": False, "requests": 0, "results": {}}):
            GAP.make(self.save(), PL.NOW, self.env, fetch=True)
        themes = set(GP.load_policy()["themes"]) if hasattr(GP, "load_policy") and "themes" in GP.load_policy() else None
        self.assertIn(("マガモ", "野鳥"), seen)                          # 下の段の種(野鳥の場所)は「野鳥」のテーマで取る
        self.assertIn(("ホシハジロ", "野鳥"), seen)
        self.assertNotIn("birds", {th for _n, th in seen})
        if themes:
            self.assertIn("野鳥", themes)

    def test_upper_tier_places_also_show_at_most_4_species(self):
        _r, html = self.make()
        block = re.search(r'<section class="place">\s*<h3>試験野鳥公園</h3>(.*?)</section>', html, re.S).group(1)
        self.assertEqual(len(re.findall(r'<li class="photo">', block)), 4)

    def test_answer_naming_a_hidden_place_fails_the_page_check(self):
        from ikimonobiyori import guide_answer_page as GAP
        got = self.save()
        p = GB.brief_dir(self.env) / f"{PL.BID}.json"
        b = json.loads(p.read_text(encoding="utf-8"))
        b["candidates"].append(cand("試験寺", state="見頃", d="2026-12-17", rank=10))
        b["facts"].append(fact("F009", "試験寺", "年内の拝観は12月19日(土)まで。"))
        PT.assign(b)
        p.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
        r = GAP.make(got, PL.NOW, self.env, fetch=False)
        self.assertFalse(r["check"]["ok"])
        self.assertEqual([x["code"] for x in r["check"]["errors"]], ["hidden_place"])
        self.assertIn("試験寺", r["check"]["errors"][0]["text"])

    def test_brief_without_tiers_keeps_the_old_page(self):
        _r, html = self.make(tiers=False)
        self.assertNotIn("tier-head", html)
        self.assertNotIn("例年の見頃にあたる場所", html)


if __name__ == "__main__":
    unittest.main()
