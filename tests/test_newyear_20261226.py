"""年末年始の仕上げ(指示書 biyori-newyear-instructions-20261226)。通信しない。"""
import unittest
from datetime import date
import helpers as H  # noqa: F401  (通信禁止)
from ikimonobiyori import answer_plan as AP, closures as C, event_picks as EP, guide_brief as GB, observations as O, page_tiers as PT


def D(*a):
    return date(*a)


SPOTS = {s["id"]: s for s in O.load_spots()["spots"]} if hasattr(O, "load_spots") else PT._spots()


class ClosedDaysData(unittest.TestCase):
    """第1部: 足した休園日。"""

    def spot(self, **k):
        return next(s for s in SPOTS.values() if s.get("closed") and all(s.get(a) == b for a, b in k.items()))

    def test_year_written_only_that_year(self):
        t = self.spot(name="三溪園")["closed"]["text"]
        for d in range(26, 32):
            self.assertIs(C.evaluate(t, D(2026, 12, d))["closed"], True)
        self.assertIs(C.evaluate(t, D(2026, 12, 25))["closed"], False)
        self.assertIs(C.evaluate(t, D(2027, 1, 1))["closed"], False)
        self.assertIs(C.evaluate(t, D(2027, 12, 26))["closed"], False)                     # 年が書いてあれば、その年だけ

    def test_center_only_closures_keep_the_place(self):
        for pid in ("obs-yacho-0010", "obs-yacho-0008"):
            s = SPOTS[pid]
            r = {"name": s["name"], "prefecture": s["prefecture"], "subject": "birds", "place_id": "ikimonobiyori:" + pid, "outlook": "見頃中の見込み", "basis": "typical"}
            for a, b in ((D(2027, 1, 2), D(2027, 1, 3)), (D(2026, 12, 31), D(2027, 1, 1))):
                self.assertEqual(PT.tier_of(r, [], a, PT.policy(), last=b)[0], "typical", s["name"])
            row = {"name": s["name"], "closed": s["closed"], "closed_on": O.closed_on(s, [D(2026, 12, 31), D(2027, 1, 1)])}
            self.assertTrue(all(x["closed"] is True for x in row["closed_on"]))              # センターは休み
            self.assertTrue(AP._facility_only(row))                                          # 場所は休みにしない(計画でも外さない)
        self.assertFalse(AP._facility_only({"closed": {"text": "毎週月曜"}}))
        self.assertFalse(AP._facility_only({}))

    def test_kitamoto_hours_in_new_year(self):
        s = SPOTS["obs-yacho-0008"]
        self.assertIn("16時まで", s["hours"]["text"])
        self.assertEqual([x["closed"] for x in O.closed_on(s, [D(2027, 1, 2), D(2027, 1, 3)])], [False, False])


class NewYearEvents(unittest.TestCase):
    """第2部: 北本の年始の行事。"""

    def pick(self, a, b, today=D(2026, 12, 26)):
        return EP.select({"periods": [(a, b)]}, today, EP.cfg())

    def test_postcards_are_offered_and_resting_programs_are_not(self):
        rows = self.pick("2027-01-02", "2027-01-03")
        titles = [r["events"][0]["title"] for r in rows if r["facility"]["id"] == "kitamoto-events"]
        self.assertEqual(titles, ["お年玉企画! オリジナルポストカードプレゼント"])
        from ikimonobiyori import event_index as EI
        on = [e["title"] for e in EI.build(D(2026, 12, 26))["events"] if e["facility"] == "kitamoto-events"
              and (e.get("date") or e["start"]) <= "2027-01-03" and (e.get("date") or e["end"]) >= "2027-01-02"]
        self.assertEqual(on, titles)                                                          # 休みの定例自然かんさつ会・しぜん工作教室は無い

    def test_line_uses_the_kind_and_observation_lines_do_not_change(self):
        L = EP.cfg()["line"]
        got = L.format(facility="ア", kind="観察会", title="イ", when="ウ", target="", signup="エ")
        self.assertEqual(got, "アの観察会「イ」: ウ。エ。")
        self.assertIn("アのイベント「イ」", L.format(facility="ア", kind="イベント", title="イ", when="ウ", target="", signup="エ"))

    def test_nickname_is_the_same_place(self):
        self.assertEqual(O.place_alias_table()["三井金属北本自然観察公園"], "北本自然観察公園")
        self.assertEqual(O.place_alias_keys()[O._key("三井金属北本自然観察公園")], O._key("北本自然観察公園"))


if __name__ == "__main__":
    unittest.main()
