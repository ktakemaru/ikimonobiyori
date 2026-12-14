"""ask brief の 2 つの引数(2026-12-01。指示書 biyori-day-instructions-20261201 第2部 2-1)。通信しない。
- --no-refresh: 候補の現況のページを読み直さない。通信の入口(取得・通信の許可の判定)を呼ばない。auto_refresh は通信しないときと同じ形で、
  refused に引数で切ったことが入る。読み直せなかったページの missing の文は、通信しないときと同じ形。
- --origin: 出発地を引数で渡す(質問の文から取り出すときと同じ表の名前)。origin_source は argument。距離・範囲の決まりの文がその出発地になる。
  表に無い名前は推測せず、終了コード 2(資料を作らない)。
- どちらも省いたら今までどおり(資料の id・決まり・出発地の決め方が同じ)。"""
import hashlib
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from unittest import mock

import helpers as H  # noqa: F401  (通信禁止)
from jsonschema import Draft202012Validator

from ikimonobiyori import ask
from ikimonobiyori import auto_refresh as AU
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import netbudget as NB
from ikimonobiyori import origins

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 11, 27, 9, 0, tzinfo=JST)
Q = "今週末の紅葉の情報は?"
SCHEMA = json.loads((H.ROOT / "ikimonobiyori" / "schemas" / "guide-brief.schema.json").read_text(encoding="utf-8"))
TARGET = {"url": "https://example.invalid/koyo.html", "name": "三溪園", "subject": "autumn_leaves", "kind": "current",
          "publisher": "公益財団法人三溪園保勝会", "current_date": "2026-11-20", "last_read": None}


def _boom(*a, **k):
    raise AssertionError("通信の入口を呼んだ")


class _DataDir(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="ikimono-origin-norefresh-")
        cls.env = mock.patch.dict(os.environ, {"IKIMONOBIYORI_DATA_DIR": cls.tmp.name})
        cls.env.start()
        GB._HOSTS = None

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        GB._HOSTS = None
        cls.tmp.cleanup()


class NoRefresh(_DataDir):
    def test_run_with_refuse_does_not_touch_the_network(self):
        with mock.patch.object(NB, "refusal", _boom), mock.patch.object(AU, "_getter", _boom):
            out = AU.run([TARGET], now=NOW, refuse="--no-refresh の引数で読み直しを切った")
        self.assertEqual(out["refused"], "--no-refresh の引数で読み直しを切った")
        self.assertEqual(out["requests"], 0)
        self.assertEqual([(p["result"], p["detail"]) for p in out["pages"]], [("failed", "通信しない(--no-refresh の引数で読み直しを切った)")])

    def test_same_shape_as_refused_under_test(self):
        a = AU.run([TARGET], now=NOW)                        # テスト中: 通信しない(今までの形)
        b = AU.run([TARGET], now=NOW, refuse="X")
        self.assertEqual(set(a), set(b))
        self.assertEqual(set(a["pages"][0]), set(b["pages"][0]))
        self.assertTrue(a["refused"].startswith("テスト中"))

    def test_build_refreshed_no_refresh(self):
        doc0 = {"id": "b-x", "refresh_pages": [TARGET], "missing": ["前からの足りないもの"]}
        with mock.patch.object(GB, "build", lambda *a, **k: json.loads(json.dumps(doc0))), \
                mock.patch.object(NB, "refusal", _boom), mock.patch.object(AU, "_getter", _boom):
            doc = GB.build_refreshed(Q, now=NOW, no_refresh=True)
        line = GB.cfg()["auto_refresh"]["lines"]["no_refresh"]
        self.assertEqual(doc["auto_refresh"]["refused"], line)
        self.assertEqual(doc["missing"], ["前からの足りないもの", "三溪園の公式の現況(公益財団法人三溪園保勝会)を読み直せませんでした(11/20時点の記録のまま)"])
        with mock.patch.object(GB, "build", lambda *a, **k: json.loads(json.dumps(doc0))):
            under_test = GB.build_refreshed(Q, now=NOW)       # 引数なし(テスト中なので通信しない理由はテスト中)
        self.assertEqual(under_test["missing"], doc["missing"])                     # missing の文は同じ形
        self.assertTrue(under_test["auto_refresh"]["refused"].startswith("テスト中"))

    def test_cli_passes_the_flags(self):
        seen = {}

        def fake(q, **kw):
            seen.update(kw, q=q)
            return {"id": "b-x"}
        with mock.patch.object(GB, "build_refreshed", fake), mock.patch.object(GB, "save", lambda d: ("j", "m")), redirect_stdout(io.StringIO()):
            self.assertEqual(ask.main(["brief", Q, "--now", NOW.isoformat()]), 0)
            self.assertEqual((seen["origin"], seen["no_refresh"]), (None, False))      # 省いたら今までどおり
            # 2026-12-14(指示書 第2部): 既定が東京になったので、既定でない出発地の例を横浜にした(前は東京)
            self.assertEqual(ask.main(["brief", Q, "--now", NOW.isoformat(), "--no-refresh", "--origin", "横浜"]), 0)
            self.assertEqual((seen["origin"], seen["no_refresh"]), ("横浜", True))


class Origin(_DataDir):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.plain = GB.build(Q, now=NOW)
        cls.yokohama = GB.build(Q, now=NOW, origin="横浜")        # 2026-12-14: 既定が東京になったので、既定でない例を横浜にした(前は東京)
        cls.sagami = GB.build(Q, now=NOW, origin="相模原")

    def test_no_argument_is_unchanged(self):
        d = self.plain
        h = hashlib.sha1(json.dumps([Q, NOW.isoformat(), ""], ensure_ascii=False).encode("utf-8")).hexdigest()[:8]
        self.assertEqual(d["id"], f"b{NOW:%Y%m%d}-{h}")                             # 資料の id の作り方は今までどおり
        self.assertEqual((d["origin"], d["origin_source"]), ("東京", "default"))         # 2026-12-14: 既定は東京(前は横浜)
        self.assertEqual(d["rules"], list(GB.cfg()["rules"]))
        self.assertEqual(GB.build(Q, now=NOW, origin=None)["candidates"], d["candidates"])

    def test_origin_from_the_argument(self):
        for d, name in ((self.yokohama, "横浜"), (self.sagami, "相模原")):
            with self.subTest(name):
                self.assertEqual((d["origin"], d["origin_source"]), (name, "argument"))
                self.assertNotEqual(d["id"], self.plain["id"])
                self.assertEqual(d["candidates_note"], f"{name}からの距離で選びました。")
                self.assertIn(f"範囲は{name}から片道250km前後。範囲の外の場所を書かない。", d["rules"])
                self.assertFalse([r for r in d["rules"] if "東京から" in r])                  # 2026-12-14: 既定(東京)の文が残らない
                self.assertEqual([e.message for e in Draft202012Validator(SCHEMA).iter_errors(d)], [])     # 資料の形は変わらない

    def test_distances_follow_the_origin(self):
        def km(d, name):
            return next(r["distance_km"] for r in d["candidates"] if r["name"] == name)
        self.assertEqual(km(self.plain, "高尾山"), 48)            # 2026-12-14: 既定(省いた形)は東京から(前は横浜からの 39)
        self.assertEqual(km(self.sagami, "高尾山"), 13)
        self.assertEqual(km(self.yokohama, "高尾山"), 39)
        for d in (self.yokohama, self.sagami):
            self.assertTrue(all((r.get("distance_km") or 0) <= 250 for r in d["candidates"]))

    def test_range_is_measured_from_the_origin(self):
        from ikimonobiyori import catalog as CM
        pol, pt = CM.load_policy(), {"lat": 34.71, "lon": 137.73}          # 浜松の近く: 横浜から約 190km・宇都宮から約 280km
        self.assertEqual(CM.range_from(pol, pt, "横浜")["status"], "in_range")
        self.assertEqual(CM.range_from(pol, pt, "宇都宮")["status"], "out_of_range")
        far = GB.build(Q, now=NOW, origin="宇都宮")
        self.assertEqual((far["origin"], far["origin_source"]), ("宇都宮", "argument"))
        self.assertIn("範囲は宇都宮から片道250km前後。範囲の外の場所を書かない。", far["rules"])
        self.assertTrue(all((r.get("distance_km") or 0) <= 250 for r in far["candidates"]))
        q = GB.build("宇都宮から" + Q, now=NOW)                               # 質問の文の出発地と同じ候補・距離
        self.assertEqual([(r["name"], r.get("distance_km")) for r in q["candidates"]],
                         [(r["name"], r.get("distance_km")) for r in far["candidates"]])

    def test_same_as_the_origin_in_the_question(self):
        q = GB.build("相模原から" + Q, now=NOW)
        self.assertEqual(q["origin_source"], "question")
        self.assertEqual([(r["name"], r.get("distance_km")) for r in q["candidates"]],
                         [(r["name"], r.get("distance_km")) for r in self.sagami["candidates"]])

    def test_argument_wins_over_the_question(self):
        self.assertEqual(origins.choose("相模原から" + Q, arg="東京")["origin"], "東京")

    def test_unknown_origin_is_an_error(self):
        self.assertIsNone(origins.from_argument("ほげほげ村"))
        with self.assertRaises(ValueError):
            origins.choose(Q, arg="ほげほげ村")
        err = io.StringIO()
        with mock.patch.object(GB, "build_refreshed", _boom), redirect_stderr(err), redirect_stdout(io.StringIO()):
            self.assertEqual(ask.main(["brief", Q, "--now", NOW.isoformat(), "--origin", "ほげほげ村"]), 2)
        self.assertIn("出発地「ほげほげ村」は出発地の表にありません", err.getvalue())

    def test_aliases_use_the_table_name(self):
        self.assertEqual(origins.from_argument("相模原市"), "相模原")
        self.assertEqual(origins.from_argument("横浜"), "横浜")


class FollowupReplies(_DataDir):
    """docs/day-20261201-report.md の「決めてほしいこと」への返事(2026-12-01)。
    2 イ: 質問の文の出発地でも、決まりの文の「横浜から」をその出発地にする。
    3 イ: --origin に既定(横浜)と同じ名前を渡したら、省いたのと同じ資料(id も)。
    9 イ: --origin に「緯度,経度」も受ける(その実行の中だけ。手元のキャッシュに書かない)。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.plain = GB.build(Q, now=NOW)
        cls.sagami = GB.build(Q, now=NOW, origin="相模原")

    def test_question_origin_changes_the_rules(self):                       # 2 イ
        d = GB.build("相模原から" + Q, now=NOW)
        self.assertEqual((d["origin"], d["origin_source"]), ("相模原", "question"))
        self.assertIn("範囲は相模原から片道250km前後。範囲の外の場所を書かない。", d["rules"])
        self.assertFalse([r for r in d["rules"] if "東京から" in r])          # 2026-12-14: 既定は東京(前は「横浜から」)
        self.assertEqual(d["rules"], self.sagami["rules"])                  # 引数のときと同じ決まり

    def test_default_and_unknown_keep_the_rules(self):                      # 2 イ: 既定・表に無い地名(既定に戻す)は今までどおり
        self.assertEqual(self.plain["rules"], list(GB.cfg()["rules"]))
        u = GB.build("ほげほげ村から" + Q, now=NOW)
        self.assertEqual(u["origin_source"], "unknown")
        self.assertEqual(u["rules"], list(GB.cfg()["rules"]))
        f = GB._rules_for(GB.cfg(), {"origin": "相模原", "origin_source": "follow_up"})
        self.assertIn("範囲は相模原から片道250km前後。範囲の外の場所を書かない。", f)

    def test_default_name_is_the_same_as_omitted(self):                     # 3 イ
        for name in ("東京",):                                            # 2026-12-14: 既定は東京(前は横浜・横浜市)
            with self.subTest(name):
                d = GB.build(Q, now=NOW, origin=name)
                self.assertEqual(json.dumps(d, ensure_ascii=False, sort_keys=True), json.dumps(self.plain, ensure_ascii=False, sort_keys=True))
        self.assertIsNone(origins.argument_or_none("東京"))
        self.assertEqual(origins.argument_or_none("横浜"), "横浜")
        self.assertEqual(origins.argument_or_none("横浜市"), "横浜市")
        self.assertEqual(origins.argument_or_none("ほげほげ村"), "ほげほげ村")    # 表に無い名前は choose がエラーにする

    def test_default_name_in_the_cli(self):                                 # 3 イ: CLI でも省いたのと同じ引数で build_refreshed を呼ぶ
        seen = {}

        def fake(q, **kw):
            seen.update(kw)
            return {"id": "b-x"}
        with mock.patch.object(GB, "build_refreshed", fake), mock.patch.object(GB, "save", lambda d: ("j", "m")), redirect_stdout(io.StringIO()):
            self.assertEqual(ask.main(["brief", Q, "--now", NOW.isoformat(), "--origin", "東京"]), 0)      # 2026-12-14: 既定は東京
        self.assertIsNone(seen["origin"])

    def test_question_origin_wins_over_default_argument(self):              # 3 イ: 省いたのと同じなので、質問の文の出発地が使われる
        d = GB.build("相模原から" + Q, now=NOW, origin="東京")                   # 2026-12-14: 既定は東京(前は横浜)
        self.assertEqual((d["origin"], d["origin_source"]), ("相模原", "question"))

    def test_coordinates(self):                                              # 9 イ
        o = origins.lookup("相模原")
        arg = f"{o['lat']},{o['lon']}"
        d = GB.build(Q, now=NOW, origin=arg)
        self.assertEqual((d["origin"], d["origin_source"]), (arg, "argument"))          # 名前は渡された書き方のまま(コンシェルの名前と同じ)
        self.assertEqual(d["candidates_note"], f"{arg}からの距離で選びました。")
        self.assertIn(f"範囲は{arg}から片道250km前後。範囲の外の場所を書かない。", d["rules"])
        self.assertEqual([(r["name"], r.get("distance_km")) for r in d["candidates"] if r.get("distance_km") is not None],
                         [(r["name"], r.get("distance_km")) for r in self.sagami["candidates"] if r.get("distance_km") is not None])
        self.assertEqual([e.message for e in Draft202012Validator(SCHEMA).iter_errors(d)], [])
        self.assertFalse((H.Path(self.tmp.name) / "ask" / "origins_cache.json").exists())     # 手元のキャッシュに書かない

    def test_coordinate_forms(self):
        self.assertEqual(origins.from_argument(" 35.68 , 139.77 "), "35.68,139.77")
        self.assertEqual(origins.from_argument("35.68、139.77"), "35.68,139.77")
        for bad in ("135.68,139.77", "35.68,239.77", "35.68", "北緯35度,東経139度", "35.68,139.77,10"):
            with self.subTest(bad):
                self.assertIsNone(origins.from_argument(bad))
        err = io.StringIO()
        with mock.patch.object(GB, "build_refreshed", _boom), redirect_stderr(err), redirect_stdout(io.StringIO()):
            self.assertEqual(ask.main(["brief", Q, "--now", NOW.isoformat(), "--origin", "135.68,139.77"]), 2)

    def test_other_commands_do_not_take_coordinates(self):                  # guide・sources・observations の --origin は今までどおり(別の実行では引けない)
        from ikimonobiyori import catalog as CM
        with mock.patch.dict(origins._ARG_COORDS, clear=True):
            with self.assertRaises(ValueError):
                CM.resolve_origin(CM.load_policy(), "35.68,139.77")


if __name__ == "__main__":
    unittest.main()
