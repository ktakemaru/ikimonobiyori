"""2026-12-20 指示書 biyori-auto 第2部: イキモノレーダーの数字を出どころの種類ごとに確かめる(コンシェルの
tests/test_concierge_map_check_20261220.py と同じ考え方)。合成データ(通信しない)。

- 場所は名前ではなく場所 id で引く(資料の page_tiers.status_by_id)。名前で引く古い資料も読める。
- A 決まった文: レーダーの見える文の数字は radar.FIXED の文だけ。
- B 写真のクレジット: 写真の欄の各行は、その写真の記録から author_credit(meta) で作った文と一字一句同じ。
- C 場所ごとの事実: マークの data-s の数字は、そのマークの場所 id の記録にある値だけ。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide
from ikimonobiyori import guide_answer_page as GAP
from ikimonobiyori import page_tiers as PT
from ikimonobiyori import plan_page
from ikimonobiyori import radar as RD


def fact(fid, place, text, observed="2026-12-16", kind="current", source="試験の協会"):
    return {"id": fid, "kind": kind, "place": place, "content": f"{place}: {text}", "source": source, "url": "https://example.org/x",
            "observed": observed, "read_at": "2026-12-18T10:00:00+09:00", "fields": {"state": text}}


def cand(name, pid, city=None, **kw):
    return {"name": name, "place_id": pid, "city": city, "subject": "birds", "basis": "current", "current_state": "状態不明",
            "current_date": "2026-12-16", "chosen": False, "rank": None, "lat": 35.6, "lon": 139.8, **kw}


def brief(cands, facts):
    b = {"dates": {"today": "2026-12-19", "periods": [["2026-12-26", "2026-12-27"]]}, "candidates": cands, "facts": facts}
    PT.assign(b)
    return b


def radar_page(pts):
    html, _m = RD.build(pts, {"name": "東京", "lat": 35.681, "lon": 139.767})
    return "<html><body><main>" + html + "</main></body></html>"


def pt(r, b, **kw):
    return {"name": r["name"], "subject": r["subject"], "tier": "this_year", "lat": r["lat"], "lon": r["lon"],
            "place_id": r.get("place_id"), "state": PT.radar_state(r, b), **kw}


class PlaceFacts(unittest.TestCase):
    def setUp(self):
        self.b = brief([cand("試験白鳥の郷", "ikimonobiyori:x-1"), cand("試験の池", "ikimonobiyori:y-1")],
                       [fact("F1", "試験白鳥の郷", "白鳥の飛来数が278羽に"), fact("F2", "試験の池", "カモの確認数 86羽", observed="2026-12-15")])
        self.x, self.y = self.b["candidates"]

    def test_status_by_id_and_old_name_status_both_written(self):
        t = self.b["page_tiers"]
        self.assertEqual(t["status_by_id"]["ikimonobiyori:x-1"]["fact"], "F1")
        self.assertEqual(t["status"]["試験白鳥の郷"]["fact"], "F1")             # コンシェルが読む名前の形は残す

    def test_own_numbers_pass(self):
        page = radar_page([pt(self.x, self.b), pt(self.y, self.b)])
        self.assertIn("白鳥の飛来数が278羽に(12月16日時点・試験の協会)", page)
        self.assertEqual(RD.check(page, PT.radar_sources(self.b)), [])

    def test_number_of_place_y_in_the_text_of_place_x_fails(self):
        bad = dict(pt(self.x, self.b), state="白鳥の飛来数が86羽に(12月16日時点・試験の協会)")
        errs = RD.check(radar_page([bad, pt(self.y, self.b)]), PT.radar_sources(self.b))
        self.assertEqual([(e["kind"], e["number"], e["place"]) for e in errs], [("C", "86", "試験白鳥の郷")])

    def test_mark_without_its_record_fails(self):
        errs = RD.check(radar_page([pt(self.x, self.b)]), {})
        self.assertTrue(errs and all(e["kind"] == "C" for e in errs))

    def test_old_brief_without_status_by_id_reads_by_name(self):
        old = {**self.b, "page_tiers": {k: v for k, v in self.b["page_tiers"].items() if k != "status_by_id"}}
        self.assertEqual(PT.status_for(self.x, old)["fact"], "F1")
        self.assertTrue(PT.radar_state(self.x, old).startswith("白鳥の飛来数が278羽に"))


class SameName(unittest.TestCase):
    def test_two_places_with_the_same_name_do_not_mix(self):
        b = brief([cand("試験の池", "ikimonobiyori:a-1", city="甲市"), cand("試験の池", "ikimonobiyori:b-1", city="乙市")],
                  [fact("F1", "試験の池(甲市)", "カモの確認数 100羽"), fact("F2", "試験の池(乙市)", "カモの確認数 200羽", observed="2026-12-17"),
                   fact("F3", "試験の池", "カモの確認数 300羽", observed="2026-12-18")])     # 名前だけの事実はどちらの場所か分からない
        a, c = b["candidates"]
        by_id = b["page_tiers"]["status_by_id"]
        self.assertEqual(by_id["ikimonobiyori:a-1"]["fact"], "F1")
        self.assertEqual(by_id["ikimonobiyori:b-1"]["fact"], "F2")
        self.assertIn("100羽", PT.radar_state(a, b))
        self.assertIn("200羽", PT.radar_state(c, b))
        src = PT.radar_sources(b)
        self.assertEqual(RD.check(radar_page([pt(a, b), pt(c, b)]), src), [])
        swapped = [dict(pt(a, b), state=PT.radar_state(c, b)), pt(c, b)]        # 甲市の池のマークに乙市の池の文
        errs = RD.check(radar_page(swapped), src)
        self.assertEqual({(e["kind"], e["number"]) for e in errs}, {("C", "200"), ("C", "17")})


class SameNameSamePlace(unittest.TestCase):
    def test_same_place_under_two_subjects_keeps_its_facts(self):
        b = brief([cand("試験公園", "ikimonobiyori:hana-1", city="甲市", subject="flowers"),
                   cand("試験公園", "ikimonobiyori:kouyou-1", city="甲市", subject="autumn_leaves")],
                  [fact("F1", "試験公園", "見頃 12月16日")])
        by_id = b["page_tiers"]["status_by_id"]
        self.assertEqual(by_id["ikimonobiyori:hana-1"]["fact"], "F1")
        self.assertEqual(by_id["ikimonobiyori:kouyou-1"]["fact"], "F1")


    def test_city_with_and_without_ward_is_one_place(self):
        b = brief([cand("試験公園", "ikimonobiyori:hana-1", city="甲市"),
                   cand("試験公園", "ikimonobiyori:obs-yacho-1", city="甲市南区")],
                  [fact("F1", "試験公園", "見頃 12月16日")])
        self.assertEqual(b["page_tiers"]["status_by_id"]["ikimonobiyori:obs-yacho-1"]["fact"], "F1")

    def test_missing_city_is_not_a_different_place(self):
        b = brief([cand("試験公園", "ikimonobiyori:hana-1", city="甲市"), cand("試験公園", "ikimonobiyori:hana-2", city=None)],
                  [fact("F1", "試験公園", "見頃 12月16日")])
        self.assertEqual(b["page_tiers"]["status_by_id"]["ikimonobiyori:hana-2"]["fact"], "F1")


class NoIdPlace(unittest.TestCase):
    def test_place_without_id_named_differently_in_the_answer(self):
        r = cand("荒川河川敷・わんど広場(足立区)", None)
        b = brief([r], [fact("F1", "荒川河川敷・わんど広場(足立区)", "カモの確認数 12羽")])
        p = dict(pt(r, b, key=PT.mark_key_of(r)), name="荒川河川敷")          # ページの文の名前(候補の名前と少し違う)
        page = radar_page([p])
        self.assertIn('data-id="name:荒川河川敷・わんど広場(足立区)"', page)
        self.assertEqual(RD.check(page, PT.radar_sources(b)), [])


class Fixed(unittest.TestCase):
    def test_built_text_passes_and_unlisted_text_with_a_number_fails(self):
        page = radar_page([{"name": "試験3号池", "subject": "birds", "tier": "typical", "lat": 35.6, "lon": 139.8, "state": ""},
                           {"name": "座標の無い2号地", "subject": "birds", "tier": "typical", "lat": None, "lon": None}])
        self.assertEqual(RD.check(page, {}), [])                                  # 名前の中の数字は数えない
        bad = page.replace(RD.FIXED["hint"], "8か所のうち、マークを押すと出ます。")
        errs = RD.check(bad, {})
        self.assertEqual([(e["kind"], e["number"]) for e in errs], [("A", "8")])

    def test_fixed_texts_are_in_one_list(self):
        page = radar_page([{"name": "a", "subject": "birds", "tier": "typical", "lat": 35.6, "lon": 139.8}])
        for k in ("title", "hint", "legend"):
            self.assertIn(RD.FIXED[k], page)


class Credits(unittest.TestCase):
    META = {"author": "Frank Sengpiel", "license": "CC BY", "photo_page": "https://www.inaturalist.org/photos/1"}

    def page(self, line):
        return ('<html><body><main><section class="photo-credits"><h3>写真</h3><ul><li>' + line +
                ' <a href="https://www.inaturalist.org/photos/1" rel="noopener noreferrer">写真のページ(iNaturalist)</a></li></ul></section></main></body></html>')

    def credit_for(self, label):
        return f"{label}: {plan_page.author_credit(self.META, guide.load_policy()['photos'])}"

    def test_same_credit_passes(self):
        page = self.page(self.credit_for("カワセミ"))
        self.assertEqual(GAP.radar_errors(page, {"credit_for": self.credit_for}), [])

    def test_changed_license_version_fails(self):
        line = self.credit_for("カワセミ").replace("CC BY", "CC BY 4.0")
        errs = GAP.radar_errors(self.page(line), {"credit_for": self.credit_for})
        self.assertEqual([e["code"] for e in errs], ["radar_B"])

    def test_credit_without_a_photo_record_fails(self):
        errs = GAP.radar_errors(self.page("知らない鳥: 写真: x・CC BY"), {"credit_for": lambda label: None})
        self.assertEqual([e["code"] for e in errs], ["radar_B"])


if __name__ == "__main__":
    unittest.main()
