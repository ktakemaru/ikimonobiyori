"""指示書 followup §4(本人の決定 2026-12-13 の 10・11 番)。手元のカタログ(通信しない)。

10 番: 湯河原梅林を名所カタログに足す。例年の時期は入れない(公式ページは行事「梅の宴」の期間だけで、見頃の文が無い)
11 番: 越生梅林の例年の時期は紹介サイト(るるぶ&more)の 1 件だけなので、ガイドの記録の決まり(独立した出どころ 2 件で表示)に従い候補にとどめる。
      偕楽園(県の資料が 404)・曽我梅林(見頃の記載が無い)は記録しない"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import catalog as CM
from ikimonobiyori import guide


def flowers():
    return {e["name"]: e for e in CM.load_catalog("flowers")["entries"]}


class Yugawara(unittest.TestCase):
    def test_entry_without_typical_window(self):
        e = flowers()["湯河原梅林"]
        self.assertEqual(e["tags"]["flower_kinds"], ["梅"])
        self.assertEqual(e["tags"]["city"], "湯河原町")
        self.assertFalse(e.get("flower_windows"))                       # 行事の期間は例年の時期にしない
        self.assertIn("国土地理院 住所検索", e["point"]["source"])       # 2026-12-16: ページの所在地を住所検索にかけた座標(推測で書かない)
        ev = e["annual_events"][0]
        self.assertEqual((ev["name"], ev["text"], ev["publisher"]), ("梅の宴", "例年2月上旬〜3月中旬", "湯河原温泉観光協会"))


class OtherUmeSpots(unittest.TestCase):
    def test_ogose_is_only_a_candidate(self):
        e = {x["name"]: x for x in guide.committed_entries() if x.get("scope") == "place"}["越生梅林"]
        self.assertEqual(e["season"]["window"], {"start": "02-11", "end": "03-20"})
        self.assertFalse(e["season"]["shown"])                          # 紹介サイト 1 件だけなので答えには出ない
        self.assertEqual(e["tier"], "reference")

    def test_ogose_kairakuen_soga_catalog_windows_unchanged(self):
        f = flowers()
        # 2026-12-14(指示書 window-ume §3。本人の決定 3 番): 曽我梅林は県のパンフレットの例年の時期を記録したので、この一覧から外した
        # (曽我梅林の窓は tests/test_window_ume.py が見る)。越生梅林・偕楽園は今も窓なし(偕楽園は県の資料が 404 で記録していない)
        # 2026-12-14(指示書 ume-places §6。本人の決定 7 番): 偕楽園は水戸観光コンベンション協会の開花の目安を記録したので、この一覧から外した
        # (偕楽園の窓は tests/test_window_ume.py が見る)
        for n in ("越生梅林",):
            self.assertFalse(f[n].get("flower_windows"), n)


if __name__ == "__main__":
    unittest.main()
