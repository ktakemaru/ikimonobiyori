"""指示書 biyori-page-unify-instructions-20261219 の 2-4: コンシェルが読む資料の項目(段・座標・今年の現況と日付・出典・閉まる場所の注意・
いちばん新しい今年の現況)。本埜白鳥の郷(278羽・12/16)と覚園寺(年内の拝観は12月19日まで)の形を、名前を変えて作った資料で確かめる。通信しない。"""
import json
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import page_tiers as PT


def brief():
    cands = [
        {"subject": "birds", "rank": None, "name": "試験白鳥の郷", "chosen": False, "basis": "current", "current_state": "状態不明",
         "current_date": "2026-12-16", "lat": 35.8, "lon": 140.2, "coord_source": "observation_spot_coarsened", "coord_precision": "area_10km"},
        {"subject": "autumn_leaves", "rank": 1, "name": "試験寺", "chosen": False, "basis": "current", "outlook": "見頃を過ぎている見込み",
         "current_state": "見頃", "current_date": "2026-12-17", "lat": 35.33, "lon": 139.56, "coord_source": "catalog", "coord_precision": "area_1km"},
    ]
    facts = [
        {"id": "F001", "kind": "current", "place": "試験寺", "content": "試験寺: 境内のもみじはまだ見頃が続いています(12/17時点、試験の協会)",
         "source": "試験の協会", "url": "https://example.org/k", "observed": "2026-12-17", "read_at": "2026-12-18T10:00:00+09:00",
         "fields": {"state": "境内のもみじはまだ見頃が続いています。"}},
        {"id": "F114", "kind": "current", "place": "試験寺", "content": "試験寺: 境内のもみじはまだ見頃が続いています。年内の拝観は12月19日(土)まで。(12/17時点、試験の協会)",
         "source": "試験の協会", "url": "https://example.org/k", "observed": "2026-12-17", "read_at": "2026-12-19T10:13:01+09:00",
         "fields": {"state": "境内のもみじはまだ見頃が続いています。年内の拝観は12月19日(土)まで。"}},
        {"id": "F110", "kind": "current", "place": "試験白鳥の郷", "content": "試験白鳥の郷: 白鳥の確認数 86羽(11/29時点)", "source": "試験小学校",
         "url": "https://example.org/s", "observed": "2026-11-29", "read_at": "2026-12-01T10:00:00+09:00", "fields": {"state": "白鳥の確認数 86羽"}},
        {"id": "F119", "kind": "current", "place": "試験白鳥の郷", "content": "試験白鳥の郷: 白鳥の飛来数が一気に278羽に(12/16時点、試験小学校)",
         "source": "試験小学校", "url": "https://example.org/s", "observed": "2026-12-16", "read_at": "2026-12-17T03:59:48+09:00",
         "fields": {"state": "白鳥の飛来数が一気に278羽に"}},
    ]
    return {"id": "b-test", "schema": "ikimonobiyori-guide-brief/1", "question": "来週末のおすすめ", "now": "2026-12-19T10:00:00+09:00",
            "dates": {"today": "2026-12-19", "periods": [["2026-12-26", "2026-12-27"]]}, "candidates": cands, "facts": facts,
            "rules": [], "missing": [], "cards": []}


class ConciergeFields(unittest.TestCase):
    def setUp(self):
        doc = brief()
        PT.assign(doc)
        self.doc = json.loads(json.dumps(doc, ensure_ascii=False, indent=1))      # コンシェルが読むのは保存した JSON(guide_brief.save と同じ書き方)

    def cand(self, name):
        return next(r for r in self.doc["candidates"] if r["name"] == name)

    def test_latest_status_with_raw_text_date_and_source(self):
        st = self.doc["page_tiers"]["status"]["試験白鳥の郷"]
        self.assertEqual(st, {"state": "白鳥の飛来数が一気に278羽に", "date": "2026-12-16", "source": "試験小学校", "url": "https://example.org/s", "fact": "F119"})
        r = self.cand("試験白鳥の郷")
        self.assertEqual((r["page_tier"], r["lat"], r["lon"], r["coord_precision"]), ("this_year", 35.8, 140.2, "area_10km"))

    def test_closed_place_is_hidden_with_the_notice(self):
        r = self.cand("試験寺")
        self.assertEqual((r["page_tier"], r["page_tier_why"]), ("hidden", "closed"))
        self.assertEqual(r["closed"], {"until": "2026-12-19", "text": "年内の拝観は12月19日(土)まで", "fact": "F114"})
        self.assertEqual(self.doc["page_tiers"]["notices"], ["試験寺: 年内の拝観は12月19日(土)まで"])
        self.assertEqual([x["name"] for x in self.doc["page_tiers"]["shown"]], ["試験白鳥の郷"])
        self.assertEqual(self.doc["page_tiers"]["first_day"], "2026-12-26")

    def test_markdown_tells_the_answer_not_to_recommend_it(self):
        md = "\n".join(PT.md_lines(self.doc))                          # 資料の Markdown の節(guide_brief.render_md が「候補と順位」の後に入れる)
        self.assertTrue(md.startswith("## ページの段(上の段・下の段・出さない場所)"))
        sec = md
        self.assertIn("今年の裏づけがある場所: 試験白鳥の郷", sec)
        self.assertIn("出さない(対象の日より前に終わる): 試験寺", sec)
        self.assertIn("[F114]", sec)


if __name__ == "__main__":
    unittest.main()
