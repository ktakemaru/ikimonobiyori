"""2026-12-19(仮 O1): 1 つのページが 2 種類の花の時期を書いているとき(尾瀬。環境省・尾瀬保護財団のページは水芭蕉とニッコウキスゲの両方)。
- 記録の重複は「名所+URL+種類」で見る。前は「名所+URL」だけで、水芭蕉の記録が先にあると、同じ URL のニッコウキスゲの記録が捨てられ、
  ニッコウキスゲを言う出どころが 1 件になって種類が出なかった(7/15 の「ニッコウキスゲ」で尾瀬が参考に回った)。
- 資料の「例年の目安」の候補(typical_candidates)も、種類を聞いた質問では種類ごとの時期(season_by_kind)で当てる。
合成データ(通信しない)。"""
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide
from ikimonobiyori import guide_brief as GB

NOW = datetime(2026, 12, 19, 9, 0, tzinfo=timezone(timedelta(hours=9)))
P = guide.load_policy()
NAME = "試験の湿原"
MIZU = {"text": "残雪が消える5月中旬から6月中旬", "from": "5月中旬", "to": "6月中旬"}
KISUGE = {"text": "ニッコウキスゲ 7月中旬〜下旬", "from": "7月中旬", "to": "7月下旬"}
KISUGE2 = {"text": "例年の見ごろはニッコウキスゲが7月中旬〜下旬", "from": "7月中旬", "to": "7月下旬"}
KISUGE3 = {"text": "見頃 7月中旬〜8月上旬", "from": "7月中旬", "to": "8月上旬"}


def item(url, kinds, season):
    return {"theme": "花", "name": NAME, "prefecture": "群馬県", "municipality": "片品村", "kinds": kinds, "url": url,
            "origin": "fetch", "season": season}


# 発行元の表に無いホスト(区分は同じ。発行元は 3 つ)にして、表の変更で時期の選び方が変わらないようにする。同じ区分・同じ読んだ時刻なら URL の順で先のものが選ばれる
ITEMS = [item("https://www.test-a.jp/oze/", ["ミズバショウ"], MIZU), item("https://www.test-a.jp/oze/", ["ニッコウキスゲ"], KISUGE),
         item("https://www.test-b.jp/faq/", ["ミズバショウ"], {"text": "例年の見ごろはミズバショウが5月下旬〜6月上旬", "from": "5月下旬", "to": "6月上旬"}),
         item("https://www.test-b.jp/faq/", ["ニッコウキスゲ"], KISUGE2),
         item("https://www.test-c.jp/kanko/1/", ["ニッコウキスゲ"], KISUGE3)]


def recorded(env):
    with mock.patch.object(guide, "clock_now", return_value=NOW):
        for it in ITEMS:
            guide.record_candidates([it], policy=P, now=NOW, env=env)
    return [r for r in guide.all_records(env) if r["name"] == NAME]


def entry_of(rows):
    es = guide.build_entries(rows, {}, P, guide.catalog_mod.load_policy(), reviews={}, retired={"urls": set(), "names": {}})
    return next(e for e in es if e["name"] == NAME)


class SameUrlTwoKinds(unittest.TestCase):
    def test_both_kinds_are_kept(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"IKIMONOBIYORI_DATA_DIR": d}
            n1 = guide.record_candidates([ITEMS[0]], policy=P, now=NOW, env=env)[:2]
            n2 = guide.record_candidates([ITEMS[1]], policy=P, now=NOW, env=env)[:2]
            n3 = guide.record_candidates([ITEMS[1]], policy=P, now=NOW, env=env)[:2]
        self.assertEqual((n1, n2, n3), ((1, 0), (1, 0), (0, 1)))          # 種類が違えば足す。同じ種類なら今までどおり重複

    def test_the_second_kind_is_shown_with_its_own_season(self):
        with tempfile.TemporaryDirectory() as d:
            rows = recorded({"IKIMONOBIYORI_DATA_DIR": d})
        self.assertEqual(len(rows), 5)
        e = entry_of(rows)
        kinds = {k["kind"]: k for k in e["kinds"]}
        self.assertEqual((kinds["ニッコウキスゲ"]["independent_sources"], kinds["ニッコウキスゲ"]["shown"]), (3, True))
        self.assertEqual(e["independent_sources"], 3)                     # 同じ URL の 2 件は 1 つに数える
        self.assertEqual(e["season"]["text"], MIZU["text"])                # 名所の時期は今までどおり
        self.assertEqual(guide.season_for_kinds(e, ["ニッコウキスゲ"])["text"], KISUGE["text"])
        self.assertTrue(guide.season_for_kinds(e, ["ニッコウキスゲ"])["shown"])


class TypicalCandidatesUseTheKindSeason(unittest.TestCase):
    def rows(self, question, day):
        with tempfile.TemporaryDirectory() as d:
            e = entry_of(recorded({"IKIMONOBIYORI_DATA_DIR": d}))
        e = {**e, "approval": {"state": "provisional"},
             "range": {"status": "in_range", "km": 130, "from": "東京", "by_origin": {"東京": {"km": 130, "status": "in_range"}}}}
        cond = {"subjects": ["flowers"], "question": question, "periods": [[day]], "origin": "東京"}
        with mock.patch.object(guide, "build", return_value=([e], [], [])):
            return [r for r in GB.typical_candidates(cond, NOW, None, set(), GB.cfg(), set()) if r["name"] == NAME]

    def test_kisuge_in_july(self):
        rows = self.rows("ニッコウキスゲ", "2027-07-15")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["text"], rows[0]["kinds"]), (KISUGE["text"], ["ニッコウキスゲ"]))

    def test_mizubasho_in_may_is_unchanged(self):
        rows = self.rows("水芭蕉", "2027-05-25")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["text"], rows[0]["kinds"]), (MIZU["text"], ["ミズバショウ"]))

    def test_no_kind_asked_uses_the_place_season(self):
        self.assertEqual(self.rows("今週末のおすすめの花", "2027-07-15"), [])   # 種類を聞かない質問は名所の時期(水芭蕉)のまま


if __name__ == "__main__":
    unittest.main()
