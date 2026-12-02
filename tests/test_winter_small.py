"""2026-12-03(指示書 night-20261203 第2部): 冬の小さな直し。合成データ・リポジトリのデータだけ(通信しない)。
1. 「福寿草はどこで見られる?」の対象が花に決まる(梅・ロウバイと同じ語の表で)。花の名所カタログの種も同じ表で決まる
2. 括弧つきの種の名前「シモバシラ(氷の花)」が、カードの「シモバシラ」に結びつく"""
import unittest
from pathlib import Path

import yaml

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import answer_run as AR
from ikimonobiyori import guide_brief as GB
from ikimonobiyori import species_alias as SA

DATA = Path(H.ROOT) / "ikimonobiyori" / "data"
# 足していない種(理由は data/guide/policy.yaml の words のコメント): 桜の仲間はガイド型、ホタルは花ではない、1 字の「菊」は地名に当たる、コキアは葉の色づき
NOT_FLOWER_WORDS = {"ソメイヨシノ", "ゲンジボタル", "菊", "コキア", "冬桜", "寒桜", "桜", "河津桜", "しだれ桜"}


def _catalog_kinds():
    out = set()
    for e in yaml.safe_load((DATA / "catalog" / "flowers.yaml").read_text(encoding="utf-8"))["entries"]:
        out |= set((e.get("tags") or {}).get("flower_kinds") or [])
        out |= {w.get("kind") for w in e.get("flower_windows") or [] if w.get("kind")}
    return out


class FukujusoSubject(unittest.TestCase):
    def test_fukujuso_is_flowers_like_ume(self):
        for q in ("福寿草はどこで見られる?", "フクジュソウはどこで見られる?", "ふくじゅそうはどこで見られる?"):
            self.assertEqual(AR.resolve_topics(q), (["flowers"], None, False), q)
        for q in ("梅の名所と見頃は?", "ロウバイはいつ・どこで見られる?", "スイセンの名所は?"):     # 前から花になる種は同じ
            self.assertEqual(AR.resolve_topics(q)[0], ["flowers"], q)

    def test_every_flower_catalog_kind_has_a_subject(self):
        bad = []
        for k in sorted(_catalog_kinds() - NOT_FLOWER_WORDS):
            subs, gw, wild = AR.resolve_topics(f"{k}はどこで見られる?")
            if subs != ["flowers"] and not wild:
                bad.append((k, subs, gw))
        self.assertEqual(bad, [])

    def test_place_name_with_kiku_not_flowers(self):
        self.assertNotIn("flowers", AR.resolve_topics("菊名から行ける紅葉の名所")[0])


class ParenSpeciesName(unittest.TestCase):
    def test_shimobashira_groups_base_name(self):
        g = SA.word_groups()
        self.assertIn("シモバシラ", g["シモバシラ(氷の花)"])
        self.assertNotIn("チングルマ", g["チングルマ(綿毛)"])            # 括弧の前の名前がほかの種の書き方なら足さない
        self.assertEqual(SA.species_in("チングルマの綿毛"), ["チングルマ"])

    def test_cards_link_to_paren_species(self):
        q = "高尾山のシモバシラ(氷の花)は見られる?"
        cards = [{"title": "冬の花シモバシラ", "subject": "シモバシラ", "facts": ["シモバシラは秋に白い花を咲かせ、冬は茎から氷が伸びる"]}]
        self.assertEqual(GB._species_without_cards(q, cards), [])
        self.assertEqual(GB._species_without_cards(q, [{"title": "別の話", "facts": ["別の事実"]}]), ["シモバシラ(氷の花)"])


if __name__ == "__main__":
    unittest.main()
