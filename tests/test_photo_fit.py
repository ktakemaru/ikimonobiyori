"""写真の切り取り(2026-12-11)。縦長の写真を 4:3 の枠いっぱいに切り取ると、鳥の頭などが切れていた。

- ページ: 横長の写真(幅 / 高さ が photo_pool.LANDSCAPE_MIN 以上)だけ今までどおり切り取る。ほかは切らずに全体を見せる。
  → 2026-12-12(指示書 page-layout-20261212 §3-8。本人の指示): 全体を見せる形は枠に灰色の帯が出たので、ほかの写真も
  4:3 の枠に上寄りで切り抜く(帯なし)。下の PageFit はこの指示に合わせて期待値を変えた。
  → 2026-12-12 続き(指示書 page-layout-followup §2。本人の決定): 上寄りでもオオタカの頭が切れたので、縦長などは切らずに
  全体を見せ(contain)、空いたところに同じ写真のぼかした背景を敷く(帯なし)。PageFit の期待値をこの決定に合わせて変えた。
- 取りに行くとき: 使える写真のうち、横長と分かる写真を先に選ぶ(iNaturalist の original_dimensions)。
合成データ。通信しない。写真のキャッシュは消さない・変えない。
"""
import struct
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import image_size
from ikimonobiyori import photo_pool as PP
from ikimonobiyori.fetch import inat_photos as IP


def jpeg(w, h, pad=b""):
    """最小の JPEG のヘッダー(SOI・APP0・SOF0)だけ。"""
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + app0 + sof + pad


def png(w, h):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", w, h) + b"\x08\x02\x00\x00\x00"


def webp_vp8x(w, h):
    return b"RIFF" + b"\x00" * 4 + b"WEBP" + b"VP8X" + b"\x0a\x00\x00\x00" + b"\x00" * 4 + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")


class ImageSize(unittest.TestCase):
    def test_reads_width_and_height(self):
        self.assertEqual(image_size.size(jpeg(500, 750)), (500, 750))
        self.assertEqual(image_size.size(png(800, 600)), (800, 600))
        self.assertEqual(image_size.size(webp_vp8x(640, 480)), (640, 480))

    def test_unknown_is_none(self):
        for b in (b"", b"\xff\xd8\xff" + b"\x01" * 100, b"GIF89a", None):
            self.assertIsNone(image_size.size(b))
        self.assertIsNone(image_size.is_landscape(None, 1.25))


class PageFit(unittest.TestCase):
    def css_of(self, data):
        pool = PP.PhotoPool()
        tag = pool.tag({"image_type": "jpeg"}, data, "試験")
        return tag, pool.css()

    def test_portrait_and_square_show_whole_on_a_blurred_copy(self):
        for w, h in ((500, 750), (600, 600), (1100, 1000)):
            tag, css = self.css_of(jpeg(w, h))
            self.assertIn(".ph1::after", css, (w, h))
            after = css[css.index(".ph1::after"):]
            after = after[: after.index("}")]
            self.assertIn("background-size: contain", after)                 # 本体は切らずに全体
            self.assertIn("background-image: inherit", after)
            before = css[css.index(".ph1::before"):]
            before = before[: before.index("}")]
            self.assertIn("background-size: cover", before)                  # 空いたところは同じ写真のぼかし
            self.assertIn("filter: blur(", before)
            self.assertIn("brightness(", before)                              # 写真と見分けやすいように少し暗く
            self.assertIn("background-image: inherit", before)
            self.assertNotIn("center 30%", css)                               # 上寄りの切り抜きはやめた
            self.assertEqual(css.count("base64,"), 1)                         # 写真のデータは 1 回だけ
            self.assertEqual(tag, '<div class="ph ph1" role="img" aria-label="試験"></div>')   # カードの HTML は今までどおり

    def test_landscape_and_unknown_are_cropped_as_before(self):
        for data in (jpeg(1024, 683), jpeg(800, 600), b"\xff\xd8\xff" + b"\x01" * 100):
            _tag, css = self.css_of(data)
            self.assertNotIn("::before", css)
            self.assertNotIn("::after", css)
            self.assertNotIn("contain", css)
            self.assertIn("background-size: cover", css)                   # 枠の決まり(BASE_CSS)は変えていない

    def test_same_photo_once(self):
        pool = PP.PhotoPool()
        d = jpeg(500, 750)
        pool.tag({"image_type": "jpeg"}, d, "a")
        pool.tag({"image_type": "jpeg"}, d, "b")
        self.assertEqual(pool.unique, 1)
        self.assertEqual(pool.css().count(".ph1::after"), 1)
        self.assertEqual(pool.css().count("base64,"), 1)

    def test_rules_are_shared_between_portraits(self):
        pool = PP.PhotoPool()
        pool.tag({"image_type": "jpeg"}, jpeg(500, 750), "a")
        pool.tag({"image_type": "jpeg"}, jpeg(1024, 683), "b")
        pool.tag({"image_type": "jpeg"}, jpeg(600, 600), "c")
        css = pool.css()
        self.assertEqual(pool.fitted, 2)
        self.assertIn(".ph1::after, .ph3::after {", css)                     # 全体を見せる規則は 1 回だけ(横長の 2 番は含めない)
        self.assertNotIn(".ph2::", css)
        self.assertEqual(css.count("filter: blur("), 1)


class FetchPrefersLandscape(unittest.TestCase):
    PH = {"licenses": {"cc-by": "CC BY"}, "photo_size": "medium_url", "image_hosts": ["inaturalist-open-data.s3.amazonaws.com"]}

    def photo(self, pid, w=None, h=None, lic="cc-by"):
        p = {"id": pid, "license_code": lic, "attribution": f"(c) 撮影者{pid}",
             "medium_url": f"https://inaturalist-open-data.s3.amazonaws.com/photos/{pid}/medium.jpg"}
        if w:
            p["original_dimensions"] = {"width": w, "height": h}
        return p

    def pick(self, photos):
        doc = {"results": [{"id": 7, "name": "Testus testus", "default_photo": photos[0],
                            "taxon_photos": [{"photo": p} for p in photos[1:]]}]}
        ok, why = IP.usable_photo({"taxon_id": 7, "scientific": "Testus testus"}, IP.parse_taxon(doc), self.PH)
        return ok and ok["photo_id"], why

    def test_landscape_after_a_portrait_default(self):
        self.assertEqual(self.pick([self.photo(1, 1536, 2048), self.photo(2, 2048, 1536)]), (2, None))

    def test_no_landscape_keeps_the_first_usable(self):
        self.assertEqual(self.pick([self.photo(1, 1536, 2048), self.photo(2, 1000, 1000)]), (1, None))

    def test_known_landscape_first_and_no_sizes_keep_the_old_order(self):
        self.assertEqual(self.pick([self.photo(1), self.photo(2, 2048, 1536)]), (2, None))   # 大きさの分かる横長があれば先に
        self.assertEqual(self.pick([self.photo(1), self.photo(2)]), (1, None))

    def test_license_still_decides(self):
        self.assertEqual(self.pick([self.photo(1, 1536, 2048), self.photo(2, 2048, 1536, lic="cc-by-nc-nd-x")]), (1, None))



class PhenologyPrefersLandscape(unittest.TestCase):
    """花の写真(開花 > つぼみ。fetch_phenology)でも、同じ状態の中では横長と分かる写真を先に。状態の順は変えない。"""

    def run_fetch(self, routes):
        import json
        from test_stage39 import NOSLEEP, TODAY, Net
        from test_stage53 import PH, ROW

        def obs(*photos):
            return json.dumps({"results": [{"photos": [
                {"id": i, "license_code": "cc-by", "attribution": f"(c) 撮影者{i}, some rights reserved",
                 "url": f"https://inaturalist-open-data.s3.amazonaws.com/photos/{i}/square.jpg",
                 **({"original_dimensions": {"width": w, "height": h}} if w else {})} for i, w, h in photos]}]})
        net = Net({k: (200, obs(*v)) for k, v in routes.items()})
        got, _unused, _rep = IP.fetch_phenology([ROW], http_get=net.get, http_bytes=net.get_bytes, ph=PH, max_requests=20,
                                                has_cache=lambda _t: False, today=TODAY, sleep=NOSLEEP)
        return got[0]["meta"]["state"], got[0]["meta"]["photo_id"]

    def test_landscape_within_the_same_state(self):
        self.assertEqual(self.run_fetch({"term_value_id=13": [(11, 1536, 2048), (12, 2048, 1536)], "term_value_id=15": []}), ("開花", 12))

    def test_state_order_wins_over_shape(self):
        self.assertEqual(self.run_fetch({"term_value_id=13": [(11, 1536, 2048)], "term_value_id=15": [(22, 2048, 1536)]}), ("開花", 11))

    def test_no_sizes_keep_the_old_choice(self):
        self.assertEqual(self.run_fetch({"term_value_id=13": [(11, None, None), (12, None, None)], "term_value_id=15": []}), ("開花", 11))


if __name__ == "__main__":
    unittest.main()
