"""開いた質問に足す「参加できるイベント」「自分でできる観察」と、レーダーのイベントのマーク(本人の決定 2026-12-23)。合成データ(通信しない)。"""
import re
import unittest
from datetime import date, datetime

import helpers  # noqa: F401  通信禁止

from ikimonobiyori import event_picks as EP
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import radar as RD
from ikimonobiyori import solo_watch as SW

NOW = datetime.fromisoformat("2026-12-23T12:00:00+09:00")
Q = "今週末のおすすめを教えて"
COND = {"route": "plan", "periods": [["2026-12-26", "2026-12-27"]], "subjects": ["autumn_leaves", "flowers", "birds"]}


def ledger(**kw):
    def ev(fac, title, d, **k):
        return {"facility": fac, "kind": "観察会", "title": title, "topics": ["自然"], "date": d, "time": "14時から15時", "url": f"https://{fac}.example.org/e.html", **k}
    facs = [{"id": i, "name": n, "prefecture": "埼玉県", "city": "北本市", "approval": {"status": "approved"}} for i, n in (("a", "試験の自然公園"), ("b", "試験の森"), ("c", "試験の館"))]
    return {"facilities": facs, "events": [ev("a", "定例の会", "2026-12-26", signup="none"), ev("a", "定例の会", "2026-12-27", signup="none"),
                                           ev("b", "締め切った会", "2026-12-26", signup="advance", deadline="2026-12-20"),
                                           ev("b", "申し込む会", "2026-12-27", signup="advance", deadline="2026-12-25"),
                                           ev("c", "来月の会", "2027-01-10", signup="none"), ev("c", "分からない会", "2026-12-26", signup="unknown")]}


def picks(q=Q, **cond):
    c = GB.cfg()
    F = GB._Facts(c, set())
    return EP.add(F, q, {**COND, **cond}, NOW, c, doc=ledger()), F.rows


class Events(unittest.TestCase):
    def test_at_most_two_open_events_first_and_no_closed_ones(self):
        rows, facts = picks()
        self.assertEqual([r["title"] for r in rows], ["定例の会", "申し込む会"])
        self.assertIn("2026年12月26日(土)・2026年12月27日(日) 14時から15時", facts[0]["content"])
        self.assertIn("公式ページで", facts[1]["content"])
        self.assertTrue(all(f["kind"] == "event" for f in facts))

    def test_only_open_questions(self):
        self.assertEqual(picks("埼玉のおすすめは?", region="埼玉")[0], [])
        self.assertEqual(picks("今週末、野鳥を見るならどこ?", subjects=["birds"])[0], [])
        self.assertEqual(picks("今週末、氷の花は見られる?")[0], [])
        self.assertEqual(picks(route="event")[0], [])
        self.assertEqual(picks(periods=[["2027-03-06", "2027-03-07"]])[0], [])

    def test_verify_needs_one_event(self):
        b = {"event_picks": picks()[0]}
        self.assertEqual([e["code"] for e in EP.errors("水仙が見頃です。", b)], ["event_pick_missing"])
        self.assertEqual(EP.errors("試験の自然公園「定例の会」があります。", b), [])
        self.assertEqual(EP.errors("水仙が見頃です。", {}), [])


class Radar(unittest.TestCase):
    def test_event_mark_button_and_number_check(self):
        rows, facts = picks()
        brief = {"event_picks": rows, "facts": facts}
        place = {"name": "池", "subject": "birds", "tier": "typical", "lat": 35.6, "lon": 139.8}
        html, _m = RD.build([place] + EP.marks(brief))
        self.assertIn('data-k="events"', html)
        self.assertEqual(re.findall(r'data-f="([^"]+)"', html)[-1], "events")
        self.assertEqual(RD.check(html, EP.radar_sources(brief)), [])
        self.assertTrue(RD.check(html.replace("14時から", "13時から"), EP.radar_sources(brief)))
        self.assertNotIn("events", re.findall(r'data-f="([^"]+)"', RD.build([place])[0]))      # イベントが無いページは今までどおり


class Solo(unittest.TestCase):
    def test_one_item_in_season_and_none_out_of_season(self):
        c = GB.cfg()
        F = GB._Facts(c, set())
        got = SW.add(F, Q, COND, NOW, c)
        self.assertEqual(len(F.rows), 1)
        self.assertIn(got["name"], F.rows[0]["content"])
        self.assertEqual(SW.pick(date(2026, 12, 26)), SW.pick(date(2026, 12, 26)))
        self.assertIsNone(SW.pick(date(2026, 7, 4)))
        self.assertEqual(len({SW.pick(date(2026, 12, d))["name"] for d in (5, 12, 19, 26)}), 4)      # 週ごとに変わる

    def test_every_item_has_source_and_care(self):
        for x in SW.load()["items"]:
            for k in ("how", "fact", "care", "publisher", "url", "checked_on"):
                self.assertTrue(x.get(k), (x["name"], k))

    def test_verify_needs_it(self):
        b = {"solo_watch": {"name": "落ち葉の音さがし", "fact_id": "F001"}}
        self.assertEqual([e["code"] for e in SW.errors("水仙が見頃です。", b)], ["solo_watch_missing"])
        self.assertEqual(SW.errors("「落ち葉の音さがし」もできます。", b), [])


if __name__ == "__main__":
    unittest.main()
