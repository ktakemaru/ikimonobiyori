"""2026-12-19(仮 D1): 「いつ・どこ」の資料(season_place)でも、種類ごとの時期(season_by_kind)がある名所は、聞かれた種類の時期を使う。
岩本山公園は名所の時期が桜になり、「梅の名所」で梅の時期が消えていた(本人の決定 6: 梅を聞けば梅の時期)。
神代植物公園のカタクリの行は、ほかの種類の時期が消されたあと、サザンカのページを出典にしていた。
置いてあるガイドのカタログ(data/guide/catalog.yaml)を読む。通信しない。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import season_place as S


def row(question, name):
    sp = S.resolve_species(question)
    hit = [r for r in S.gather(sp, S._default_origin()) if r["name"] == name]
    assert hit, (question, name)
    return hit[0]


class SeasonPlaceByKind(unittest.TestCase):
    def test_ume_uses_ume_season_at_iwamotoyama(self):
        r = row("梅", "岩本山公園")
        self.assertEqual((r["start"], r["end"]), ("01-01", "03-31"))
        self.assertIn("梅", r["season"])

    def test_katakuri_uses_the_katakuri_source(self):
        r = row("カタクリ", "神代植物公園")
        self.assertEqual(r["url"], "https://www.tokyo-park.or.jp/special/migoro/spring.html")
        self.assertEqual((r["start"], r["end"]), ("04-01", "05-31"))

    def test_place_season_kind_is_unchanged(self):
        r = row("サザンカ", "北の丸公園")
        self.assertEqual(r["url"], "https://www.env.go.jp/garden/kokyogaien/news/2009/10/74.html")


if __name__ == "__main__":
    unittest.main()
