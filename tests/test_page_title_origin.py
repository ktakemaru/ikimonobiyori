"""2026-12-15(本人の決定。12/15 の報告 9章 6番): 写真つきページの題。合成データ(通信しない)。
1. 出発地を言った質問の題は「今週末のおすすめ(横浜から・12/19・12/20)」の形(出発地を題の頭に付けない。「横浜駅から」の「横浜」を場所にしない)。
2. 出発地を言わなかったときは今までどおり(出発地は題に入れない)。
3. 「梅の名所を教えて」のように題がテーマだけになるときは「梅の名所」(質問の形に合う題)。"""
import json
import tempfile
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import guide_answer_page as GAP
from ikimonobiyori import guide_brief as GB


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = {"IKIMONOBIYORI_DATA_DIR": self.tmp.name}

    def doc(self, question, *, intent="plan", route="plan", origin="東京", origin_source="default", subjects=("autumn_leaves", "flowers", "birds"),
            periods=(("2026-12-19", "2026-12-20"),), cands=()):
        bid = "b20261215-title01"
        d = GB.brief_dir(self.env)
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{bid}.json").write_text(json.dumps({
            "id": bid, "question": question, "subjects": list(subjects), "candidates": [{"name": n} for n in cands],
            "intent": intent, "route": route, "origin": origin, "origin_source": origin_source,
            "dates": {"periods": [list(p) for p in periods]}}, ensure_ascii=False), encoding="utf-8")
        return {"brief": bid, "question": question}

    def page(self, *a, **k):
        return GAP.page_title(self.doc(*a, **k), self.env)


class OriginInParens(Base):
    def test_origin_goes_into_the_parentheses(self):
        self.assertEqual(self.page("横浜駅から 今週末のおすすめを教えて、artifactにして", origin="横浜", origin_source="question"),
                         "今週末のおすすめ(横浜から・12/19・12/20)")

    def test_origin_without_station(self):
        self.assertEqual(self.page("横浜から今週末のおすすめを教えて", origin="横浜", origin_source="question"),
                         "今週末のおすすめ(横浜から・12/19・12/20)")

    def test_no_origin_is_unchanged(self):
        self.assertEqual(self.page("今週末のおすすめを教えて、artifactにして"), "今週末のおすすめ(12/19・12/20)")

    def test_origin_without_date_words(self):
        self.assertEqual(self.page("横浜駅から 梅の名所を教えて", intent="knowledge", route="season_place", origin="横浜", origin_source="question",
                                   subjects=("flowers",), periods=()), "梅の名所(横浜から)")

    def test_the_title_for_the_reply_keeps_its_form(self):
        """会話の案内の文などに使う title_for は、出発地を頭に付ける今までの形(「横浜」を場所に読まない直しだけ)。"""
        g = self.doc("横浜駅から 今週末のおすすめを教えて", origin="横浜", origin_source="question")
        self.assertEqual(GAP.title_for(g, self.env), "横浜から 今週末のおすすめ")


class ThemeOnlyTitle(Base):
    def test_ume_meisho(self):
        self.assertEqual(self.page("梅の名所を教えて", intent="knowledge", route="season_place", subjects=("flowers",), periods=()), "梅の名所")

    def test_fuyuzakura_is_unchanged(self):
        self.assertEqual(self.page("冬桜はいつ見られる?", intent="normal", route="season_place", subjects=("flowers",), periods=()),
                         "冬桜の名所と時期")

    def test_knowledge_without_topic_word_stays(self):
        self.assertEqual(self.page("梅について教えて", intent="knowledge", route="season_place", subjects=("flowers",), periods=()), "梅")


if __name__ == "__main__":
    unittest.main()
