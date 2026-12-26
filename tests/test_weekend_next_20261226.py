"""次の直し(指示書 biyori-next-instructions-20261226)。通信しない。"""
import math
import re
import unittest
from datetime import date
import helpers as H  # noqa: F401  (通信禁止)
from ikimonobiyori import closures as C, event_picks as EP, page_tiers as PT, radar as RD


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


if __name__ == "__main__":
    unittest.main()
