"""座標の出どころの欄(point.source・checked_on)と、ID の無い候補に同じ名所の座標を足す読み込み(2026-12-16)。通信なし・合成データ。"""
import json
import unittest
from pathlib import Path

import helpers as H  # noqa: F401  (通信禁止)
from jsonschema import Draft202012Validator

from ikimonobiyori import catalog
from ikimonobiyori import guide_brief as GB

SCHEMA = json.loads((Path(catalog.__file__).parent / "schemas" / "site-catalog.schema.json").read_text(encoding="utf-8"))


def flower(name, pref, point=True, subject="flowers", **kw):
    e = {"name": name, "subjects": [subject], "tags": {"prefecture": pref}, "location_precision": "area_1km", **kw}
    if point:
        e["point"] = {"lat": 35.12, "lon": 139.12, "elevation_m": None}
    return e


class PointSource(unittest.TestCase):
    def errs(self, point):
        sub = {"$ref": "#/$defs/entry/properties/point", "$defs": SCHEMA["$defs"]}
        return [e.message for e in Draft202012Validator(sub).iter_errors(point)]

    def test_point_with_and_without_source(self):
        base = {"lat": 35.1, "lon": 139.1, "elevation_m": None}
        self.assertEqual(self.errs(base), [])
        self.assertEqual(self.errs({**base, "source": "所在地: 試験、座標: 国土地理院 住所検索(2026-12-16)", "checked_on": "2026-12-16"}), [])
        self.assertTrue(self.errs({**base, "checked_on": "きょう"}))
        self.assertTrue(self.errs({**base, "memo": "x"}))


class PlaceByName(unittest.TestCase):
    def ix(self, catalog_=None, spots=None):
        return {"catalog": catalog_ or {}, "spots": spots or {}, "mountains": {}, "coarse": {"birds": "area_10km"}}

    def sid(self, ix, name="試験梅林", pref="神奈川県", subject="flowers"):
        return GB._same_place_id({"name": name, "prefecture": pref, "subject": subject}, ix, GB.cfg())

    def test_exact_name_prefecture_and_subject(self):
        ix = self.ix({"h1": flower("試験梅林", "神奈川県")})
        self.assertEqual(self.sid(ix), "h1")
        self.assertIsNone(self.sid(ix, name="試験梅林公園"))
        self.assertIsNone(self.sid(ix, pref="東京都"))
        self.assertIsNone(self.sid(ix, subject="birds"))
        self.assertIsNone(self.sid(ix, subject=None))

    def test_no_point_or_two_places_gives_nothing(self):
        self.assertIsNone(self.sid(self.ix({"h1": flower("試験梅林", "神奈川県", point=False)})))
        self.assertIsNone(self.sid(self.ix({"h1": flower("試験梅林", "神奈川県"), "h2": flower("試験梅林", "神奈川県")})))

    def test_bird_spot_is_coarsened(self):
        s = {"name": "試験の池", "subject": "birds", "prefecture": "東京都", "bird_range": {"lat": 35.71, "lon": 139.57, "source": "試験"}}
        ix = self.ix(spots={"b1": s})
        self.assertEqual(self.sid(ix, "試験の池", "東京都", "birds"), "b1")
        p = GB._place_of({GB.PLACE_SRC_KEY: "b1"}, ix, GB.cfg())
        self.assertEqual((p["lat"], p["lon"], p["coord_precision"]), (35.7, 139.6, "area_10km"))

    def test_rows_with_id_or_merged_are_not_changed(self):
        keys = dict.fromkeys(GB.PLACE_KEYS)
        a = {"name": "国営昭和記念公園", "prefecture": "東京都", "subject": "flowers", **keys}
        b = {**a, "merged_from": ["別の名前"]}
        c = {**a, "place_id": "ikimonobiyori:x"}
        GB.fill_places_by_name([a, b, c], GB.cfg())
        self.assertEqual((a["place_id"], a["coord_source"]), ("ikimonobiyori:hana-0004", "catalog"))
        self.assertIsNone(b["lat"])
        self.assertEqual((c["place_id"], c["lat"]), ("ikimonobiyori:x", None))


if __name__ == "__main__":
    unittest.main()
