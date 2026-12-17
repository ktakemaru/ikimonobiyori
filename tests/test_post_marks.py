"""ブログの一覧のページの控えに、記事ごとの投稿の日付の区切りを足す(2026-12-17 の I4)。通信なし。"""
import unittest

import helpers as H  # noqa: F401  (通信禁止)

from ikimonobiyori import auto_refresh as AU

TEXT = "本埜白鳥の郷\nご注意を!近所で通行止めの工事が…。\n 2026年12月13日 09時00分\n<12月13日(日)午前7時半頃の様子>\n200羽、目前!\n 2026年12月7日 08時00分\n<12月6日(日)午前9時半ごろ>"


class PostMarks(unittest.TestCase):
    def test_each_post_gets_its_own_date(self):
        rows = AU.mark_posts(TEXT).split("\n")
        i = rows.index("200羽、目前!")
        self.assertEqual(rows[i - 1], "【ここから別の記事: 2026年12月7日の投稿】")           # 上の記事の 12/13 ではない
        self.assertEqual(rows[rows.index("ご注意を!近所で通行止めの工事が…。") - 1], "【ここから別の記事: 2026年12月13日の投稿】")
        self.assertEqual([r for r in rows if not r.startswith("【ここから")], TEXT.split("\n"))  # 本文は変えない

    def test_other_pages_are_unchanged(self):
        for t in ("開園のお知らせ\n2026年12月7日", "更新日 2026年12月7日 08時00分 です\n本文", ""):
            self.assertEqual(AU.mark_posts(t), t)


if __name__ == "__main__":
    unittest.main()
