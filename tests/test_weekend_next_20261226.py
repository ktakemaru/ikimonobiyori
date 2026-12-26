"""次の直し(指示書 biyori-next-instructions-20261226)。通信しない。"""
import math
import re
import unittest
from datetime import date
import helpers as H  # noqa: F401  (通信禁止)
from ikimonobiyori import closures as C, event_picks as EP, guide_brief as GB, observations as O, page_tiers as PT, radar as RD


def D(*a):
    return date(*a)


CENTER = {"name": "神奈川県自然環境保全センター", "prefecture": "神奈川県", "subject": "flowers", "outlook": "見頃中の見込み", "basis": "typical"}
BIRDS = {"name": "東京港野鳥公園", "prefecture": "東京都", "subject": "birds", "place_id": "ikimonobiyori:obs-yacho-0011", "outlook": "見頃中の見込み", "basis": "typical"}


class ClosedDays(unittest.TestCase):
    """第1部: 休園日の決まりで、対象の日が全部休みの場所を出さない。"""

    def tier(self, r, a, b, P=None):
        return PT.tier_of(r, [], a, P or PT.policy(), last=b)

    def test_hidden_when_closed_on_every_day(self):
        for r in (CENTER, BIRDS):
            t, why, cl = self.tier(r, D(2027, 1, 2), D(2027, 1, 3))
            self.assertEqual((t, why), ("hidden", "closed"), r["name"])
            self.assertEqual(cl["text"], "1/2・1/3は休みです(公式の休園日の案内)")
            self.assertEqual(cl["until"], "2026-12-27")

    def test_shown_when_open_on_any_day(self):
        for r in (CENTER, BIRDS):
            self.assertEqual(self.tier(r, D(2026, 12, 26), D(2026, 12, 27))[0], "typical")
            self.assertEqual(self.tier(r, D(2027, 1, 4), D(2027, 1, 5))[0], "typical")         # 1/5 は開いている
        self.assertEqual(self.tier({**CENTER, "prefecture": "東京都"}, D(2027, 1, 2), D(2027, 1, 3))[0], "typical")      # 同じ名前の別の場所
        P = PT.policy()
        self.assertEqual(self.tier(CENTER, D(2027, 1, 2), D(2027, 1, 3), {**P, "closed_days": {**P["closed_days"], "enabled": False}})[0], "typical")

    def test_parks_you_can_still_enter(self):
        for pid, n in (("obs-yacho-0002", "舞岡公園"), ("obs-yacho-0003", "横浜自然観察の森")):           # 園の中の施設だけの休み
            r = {"name": n, "prefecture": "神奈川県", "subject": "birds", "place_id": "ikimonobiyori:" + pid, "outlook": "見頃中の見込み", "basis": "typical"}
            self.assertEqual(self.tier(r, D(2027, 1, 2), D(2027, 1, 3))[0], "typical", n)

    def test_reading_the_rules(self):
        ev = lambda t, *d: C.evaluate(t, D(*d))["closed"]
        self.assertTrue(ev("12月28日から1月4日", 2027, 1, 2))
        self.assertTrue(ev("12月26日～31日", 2026, 12, 27))
        self.assertFalse(ev("12月26日～31日", 2027, 1, 2))
        t = "2026年12月28日～2027年1月4日"
        self.assertTrue(ev(t, 2027, 1, 4))
        self.assertFalse(ev(t, 2027, 12, 29))                                                 # 年が書いてあれば、その年だけ
        self.assertIsNone(ev("年末年始は休園", 2027, 1, 2))                                      # 読めない書き方は推測しない
        self.assertIsNone(ev("毎週月曜日、祝日の翌日", 2027, 1, 12))

    def test_every_rule_in_the_table_is_readable(self):
        for x in PT.policy()["closed_days"]["places"]:
            self.assertTrue(C.parse(x["text"])["rules"], x["name"])
            self.assertTrue(x["url"].startswith("https://") and x["checked_on"] and x["publisher"] and x["prefecture"])


def mark(name, lat, lon, subject="flowers", tier="this_year"):
    return {"name": name, "subject": subject, "tier": tier, "lat": lat, "lon": lon, "state": "", "species": ""}


TOKYO = {"name": "東京", "lat": 35.681, "lon": 139.767}
WEEKEND = [mark("葛西臨海公園 鳥類園", 35.6, 139.9, "birds", "typical"), mark("妙本寺", 35.32, 139.56, "autumn_leaves"), mark("瑞泉寺", 35.326, 139.575, "autumn_leaves"),
           mark("爪木崎の水仙", 34.66, 138.99), mark("国営昭和記念公園", 35.71, 139.4), mark("野川公園", 35.68, 139.52), mark("東京港野鳥公園", 35.6, 139.8, "birds"),
           mark("本埜白鳥の郷", 35.8, 140.2, "birds"), mark("定例自然かんさつ会", 36.027, 139.53, "events"), mark("森さんぽ", 35.666, 139.316, "events")]


def parts(html):
    """レーダーの HTML → [{kind, name, x, y, r, box(名前の範囲)か None}]。"""
    out = []
    for m in re.finditer(r'<g class="mk" data-k="(\w+)".*?data-n="([^"]*)".*?transform="translate\(([-\d.]+),([-\d.]+)\)">(.*?)(?=<g class="mk"|</svg>)', html, re.S):
        k, n, x, y, body = m.group(1), m.group(2), float(m.group(3)), float(m.group(4)), m.group(5)
        r = 12 * float(re.search(r"scale\(([\d.]+)\)", body).group(1))
        t = re.search(r'<text x="([-\d.]+)" y="([-\d.]+)" text-anchor="(\w+)"', body)
        box = None
        if t:
            w, tx, ty = RD.text_width(n), x + float(t.group(1)), y + float(t.group(2))
            x0 = {"start": tx, "end": tx - w, "middle": tx - w / 2}[t.group(3)]
            box = (x0, ty - 9.5, x0 + w, ty + 2)
        out.append({"kind": k, "name": n, "x": x, "y": y, "r": r, "box": box})
    return out


class RadarLayout(unittest.TestCase):
    """第2部: 名前が重ならない・同じ位置のマークが両方見える・空のボタンを出さない・答えに無い行事を出さない。"""

    def check_layout(self, places, origin=TOKYO):
        html, _ = RD.build(places, origin)
        ps = parts(html)
        self.assertEqual(len(ps), len(places))
        boxes = [(p["name"], p["box"]) for p in ps if p["box"]]
        o = re.search(r'<g transform="translate\(([-\d.]+),([-\d.]+)\)">', html)
        discs = [(p["name"], RD._disc(p["x"], p["y"], p["r"])) for p in ps] + ([("◎", RD._disc(float(o.group(1)), float(o.group(2)), 6.5))] if origin else [])
        for i, (n, b) in enumerate(boxes):
            self.assertTrue(b[0] >= 0 and b[1] >= 0 and b[2] <= RD.W and b[3] <= RD.H, n)
            for m, c in boxes[i + 1:]:
                self.assertFalse(RD._hit(b, c), (n, m))
            for m, c in discs:
                self.assertTrue(m == n or not RD._hit(b, c), (n, m))
        return ps, html

    def test_labels_do_not_overlap(self):
        ps, html = self.check_layout(WEEKEND)
        self.assertGreaterEqual(sum(1 for p in ps if p["box"]), 6)                      # 省くのは置けないものだけ
        self.assertEqual(html.count("aria-label=\"妙本寺\""), 1)
        for k in ("flowers", "autumn_leaves", "birds", "events"):                      # 絞り込みは表示を消すだけ(位置は同じ)なので、残りも重ならない
            self.check_layout([p for p in WEEKEND if p["subject"] == k])
        self.assertEqual(RD.check("<main>" + html + "</main>", {}), [])

    def test_close_marks_are_spread_a_little(self):
        ps, _ = self.check_layout(WEEKEND)
        at = {p["name"]: p for p in ps}
        a, b = at["妙本寺"], at["瑞泉寺"]
        self.assertGreaterEqual(math.hypot(a["x"] - b["x"], a["y"] - b["y"]), 14)
        fr = RD.Frame([(p["lat"], p["lon"]) for p in WEEKEND] + [(TOKYO["lat"], TOKYO["lon"])])
        for p in WEEKEND:
            x, y = fr.xy(p["lat"], p["lon"])
            self.assertLessEqual(math.hypot(at[p["name"]]["x"] - x, at[p["name"]]["y"] - y), RD.MAX_SHIFT + 0.2, p["name"])
        same = RD.spread([(100, 100), (100, 100)], [10, 10])
        self.assertGreaterEqual(math.hypot(same[0][0] - same[1][0], same[0][1] - same[1][1]), 14)
        self.assertEqual(RD.spread([(50, 50), (100, 100)], [10, 10]), [(50, 50), (100, 100)])   # 離れていれば動かさない

    def test_a_name_with_no_room_is_dropped_but_the_mark_stays(self):
        crowd = [mark(f"とても長い名前の公園{i}", 35.5 + 0.002 * i, 139.5) for i in range(8)] + [mark("遠い所", 34.0, 138.0)]
        ps, html = self.check_layout(crowd)
        self.assertLess(sum(1 for p in ps if p["box"]), 9)
        self.assertEqual(html.count('data-n="とても長い名前の公園'), 8)

    def test_buttons_only_for_kinds_on_the_map(self):
        def shown(html):
            return re.findall(r'data-f="(\w+)" aria-pressed="\w+">', html)
        two, _ = RD.build([mark("甲", 35.1, 139.1), mark("乙", 35.6, 139.9, "birds")], TOKYO)
        self.assertEqual(shown(two), ["all", "flowers", "birds"])
        one, _ = RD.build([mark("甲", 35.1, 139.1)], TOKYO)
        self.assertNotIn("data-f=", one.split("<script>")[0])

    def test_only_events_written_in_the_answer(self):
        def pick(title, fac):
            return {"title": title, "facility": fac, "facility_id": fac, "when": "12月26日(土)", "signup_text": "", "lat": 35.0, "lon": 139.0, "fact": "F1"}
        b = {"event_picks": [pick("定例自然かんさつ会", "甲の館"), pick("森さんぽ", "乙の森")]}
        text = "## 参加できるイベント\n\n- 甲の館「定例自然かんさつ会」: 12月26日(土)"
        self.assertEqual([m["name"] for m in EP.marks(b, text)], ["定例自然かんさつ会"])
        self.assertEqual(len(EP.marks(b)), 2)
        b = {"event_picks": [pick("観察会", "甲の館"), pick("観察会", "乙の森")]}
        self.assertEqual([m["state"][:3] for m in EP.marks(b, "- 乙の森「観察会」: 12月26日")], ["乙の森"])


def cur(state, day, place="試験公園", subject="flowers", norm=None, i="F1", **k):
    return {"id": i, "kind": "current", "place": place, "subject": subject, "observed": day, "source": "試験公園", "source_class": "official",
            "content": f"{place}: {state or '状態不明'}({day[5:7]}/{day[8:]}時点、試験公園)", "fields": {"state": state or "状態不明", "state_norm": norm or "状態不明"}, **k}


class PastPeak(unittest.TestCase):
    """第3部 1(4): 「見頃は過ぎ」を見頃と読まない。見頃と書いた文は今までどおり見頃。"""

    def test_past(self):
        for sub in ("autumn_leaves", "flowers"):
            for t in ("見頃は過ぎました", "見頃を過ぎています", "見ごろはもう過ぎました", "見頃のピークをほぼ過ぎていますが、まだ見ごたえのある木も所々に残っています"):
                self.assertEqual(O.normalize(sub, t), "見頃過ぎ", (sub, t))

    def test_both_is_not_called_peak(self):
        for t in ("見頃を過ぎた木もあるが、まだ楽しめる", "山頂の見頃は過ぎ、山麓は見頃です"):
            self.assertEqual(O.normalize("autumn_leaves", t), "状態不明", t)

    def test_peak_stays_peak(self):
        for t in ("見頃です", "見頃を迎えています", "見頃はまだ過ぎていません", "境内のもみじが見頃。見頃を過ぎる前にどうぞ"):
            self.assertEqual(O.normalize("autumn_leaves", t), "見頃", t)


class NoticeOnly(unittest.TestCase):
    """第3部 6(9): 休園のお知らせだけの記録を、今の様子に数えない。休園の判断には使う。"""

    def test_status_and_candidate_keep_the_real_record(self):
        seen, notice = cur("34種", "2026-12-25", subject="birds"), cur(None, "2026-12-26", subject="birds", i="F2")
        self.assertEqual(PT._status_from([notice, seen])["state"], "34種")
        self.assertIsNone(PT._status_from([notice]))
        rows = [{"state": "34種", "state_norm": "状態不明", "state_date": "2026-12-25", "read_at": "2026-12-26T08:00:00+09:00", "source_class": "official"},
                {"state": None, "state_norm": "状態不明", "state_date": "2026-12-26", "read_at": "2026-12-26T09:00:00+09:00", "source_class": "official"}]
        self.assertEqual(O.best_record(rows)["state"], "34種")
        self.assertIsNone(O.best_record(rows[1:])["state"])
        undated = {**rows[0], "state": "紅葉の状態の記載なし", "state_date": None, "read_at": "2026-11-04T08:00:00+09:00"}
        self.assertEqual(O.best_record([undated, rows[1]])["state_date"], "2026-12-26")          # 日付の無い古い記録に、新しいお知らせを負けさせない(候補の点数を変えない)

    def test_a_notice_alone_is_not_evidence_of_this_year(self):
        r = {"name": "試験公園", "subject": "birds", "basis": "current", "current_state": "状態不明", "current_date": "2026-12-26", "outlook": "見頃中の見込み"}
        self.assertEqual(PT.tier_of(r, [cur(None, "2026-12-26", subject="birds")], D(2026, 12, 26), PT.policy())[0], "typical")
        self.assertEqual(PT.tier_of(r, [cur("34種", "2026-12-25", subject="birds")], D(2026, 12, 26), PT.policy())[0], "this_year")

    def test_the_notice_still_closes_the_place(self):
        f = {"id": "F3", "kind": "safety", "place": "試験公園", "content": "試験公園: 年末年始は休園(2026年12月28日〜2027年1月4日)", "observed": None}
        r = {"name": "試験公園", "subject": "birds", "basis": "current", "current_state": "状態不明", "current_date": "2026-12-26"}
        self.assertEqual(PT.tier_of(r, [cur(None, "2026-12-26", subject="birds"), f], D(2027, 1, 2), PT.policy(), last=D(2027, 1, 3))[:2], ("hidden", "closed"))


class OtherFlower(unittest.TestCase):
    """第3部 4(7): 別の花の例年の時期で、今咲いている花の記録を隠さない。"""

    def tier(self, state, norm="見頃", typ="例年 秋バラは10月中旬～11月上旬", day="2026-12-19"):
        t = {"id": "F8", "kind": "typical", "place": "試験公園", "content": "試験公園: " + typ, "observed": None}
        r = {"name": "試験公園", "subject": "flowers", "basis": "current", "current_state": norm, "current_date": day, "outlook": "見頃を過ぎている見込み"}
        return PT.tier_of(r, [cur(state, day, norm=norm), t], D(2026, 12, 26), PT.policy())[0]

    def setUp(self):
        self._old, PT._FLOWERS = PT._FLOWERS, frozenset({"バラ", "チューリップ"})

    def tearDown(self):
        PT._FLOWERS = self._old

    def test_by_the_flower_in_the_record(self):
        self.assertEqual(self.tier("【アイスチューリップ】が見ごろ"), "this_year")
        self.assertEqual(self.tier("バラが見ごろ"), "hidden")                          # 例年の時期の花そのもの: 今までどおり
        self.assertEqual(self.tier("見ごろです"), "hidden")                            # どの花か分からない
        self.assertEqual(self.tier("チューリップは終了", "見頃過ぎ"), "hidden")
        self.assertEqual(self.tier("チューリップが見ごろ", day="2026-12-01"), "hidden")    # 古い
        self.assertEqual(self.tier("チューリップが見ごろ", typ="例年 10月中旬～11月上旬"), "hidden")     # 例年の事実が花の名前を書いていない


class Wording(unittest.TestCase):
    def test_closed_dates_say_they_are_holidays(self):
        def text(closed):
            F = GB._Facts(GB.cfg(), [])
            GB._candidate_facts(F, {"name": "試験園", "closed": {"publisher": "試験園", **closed}})
            return [f["content"] for f in F.rows if f["kind"] == "facility"][0]
        self.assertEqual(text({"text": "12月26日～31日"}), "試験園: 休園日は12月26日～31日")
        self.assertEqual(text({"text": "小谷戸の里は毎月第1・3月曜", "facility": "小谷戸の里"}), "試験園: 小谷戸の里は毎月第1・3月曜")
        self.assertEqual(text({"text": "毎週月曜休館"}), "試験園: 毎週月曜休館")

    def test_reason_matches_the_tier(self):
        rows = [{"page_tier": "this_year", "not_chosen_reason": "今年の情報がない", "score": 33.9}, {"page_tier": "typical", "not_chosen_reason": "今年の情報がない", "score": 1}]
        PT.plain_reasons(rows)
        self.assertEqual([r["not_chosen_reason"] for r in rows], [PT.policy()["reason_this_year"], "今年の情報がない"])
        self.assertEqual([r["score"] for r in rows], [33.9, 1])

    def test_typical_line_in_plain_words(self):
        f = PT.plain_typical_line
        self.assertEqual(f("例年の見頃: 国民公園協会: 12月の欄に紅葉(カエデ、ハナノキなど)(今年の情報は確認できていません)"),
                         "例年は12月にカエデやハナノキなどの紅葉が案内されています(今年の情報は確認できていません)")
        self.assertEqual(f("例年の見頃: 国民公園協会: 12月の欄に紅葉(カエデ、ハナノキなど)"), "例年は12月にカエデやハナノキなどの紅葉が案内されています")
        for t in ("例年の見頃: 11月下旬～12月下旬", None, "例年の時期は分かりません"):
            self.assertEqual(f(t), t)

    def test_takao_point(self):
        r = {"name": "高尾山", "prefecture": "東京都", "city": "八王子市", "subject": "flowers"}
        GB.add_missing_place_fields([r], GB.cfg())
        self.assertEqual((r["lat"], r["lon"], r["coord_source"]), (35.6253, 139.2436, "place_table"))


if __name__ == "__main__":
    unittest.main()
