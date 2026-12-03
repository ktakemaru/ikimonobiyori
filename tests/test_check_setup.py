"""2026-12-02 指示書 第2部: セットアップの確認(tools/check_setup.py)。通信しない。"""
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path

import helpers as H  # noqa: F401  (通信禁止)
from helpers import ROOT

_spec = importlib.util.spec_from_file_location("check_setup", ROOT / "tools" / "check_setup.py")
CS = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CS)


class CheckSetup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def run_cs(self, env, **kw):
        out = io.StringIO()
        code = CS.run(env, out=out, **kw)
        return code, out.getvalue()

    def test_ok_with_data_dir(self):
        code, text = self.run_cs({"IKIMONOBIYORI_DATA_DIR": self.tmp.name}, version=(3, 13), encoding="utf-8")
        self.assertEqual(code, 0)
        self.assertIn(f"データ置き場: {Path(self.tmp.name)}(IKIMONOBIYORI_DATA_DIR で指定)", text)
        self.assertIn("データ置き場に書き込めます", text)
        self.assertIn("セットアップは問題ありません(通信はしていません)", text)
        self.assertNotIn("[NG]", text)
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])         # 一時ファイルは残さない

    def test_unset_data_dir_shows_the_default_and_does_not_create_it(self):
        base = Path(self.tmp.name) / "local"
        env = {"LOCALAPPDATA": str(base), "IKIMONOBIYORI_DATA_DIR": ""}
        code, text = self.run_cs(env, version=(3, 13), encoding="utf-8")
        self.assertEqual(code, 0)
        self.assertIn("IKIMONOBIYORI_DATA_DIR が未設定なので、利用者ごとの既定の場所", text)
        self.assertIn("データ置き場はまだありません(最初の実行で作られます)", text)
        self.assertFalse(base.exists())
        if sys.platform == "win32":
            self.assertIn(str(base / "ikimonobiyori"), text)

    def test_missing_library_and_file_are_ng(self):
        def importer(name):
            if name == "pdfminer":
                raise ImportError(name)
            return object()
        root = Path(self.tmp.name) / "repo"
        root.mkdir()
        code, text = self.run_cs({"IKIMONOBIYORI_DATA_DIR": self.tmp.name}, root=root, version=(3, 13), importer=importer, encoding="utf-8")
        self.assertEqual(code, 1)
        self.assertIn("[NG] ライブラリ pdfminer.six がありません", text)
        self.assertIn("pip install -r requirements.txt", text)
        self.assertIn("[NG] ファイル AGENTS.md がありません", text)
        self.assertIn("[注意] Codex のフック", text)

    def test_other_python_and_encoding_are_only_notes(self):
        code, text = self.run_cs({"IKIMONOBIYORI_DATA_DIR": self.tmp.name}, version=(3, 12), encoding="cp932")
        self.assertEqual(code, 0)
        self.assertIn("[注意] Python 3.12", text)
        self.assertIn("[注意] 標準出力が cp932", text)

    def test_child_process(self):
        r = H.run_child_env([sys.executable, "-X", "utf8", str(ROOT / "tools" / "check_setup.py")], {"IKIMONOBIYORI_DATA_DIR": self.tmp.name},
                            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("セットアップは問題ありません", r.stdout)


if __name__ == "__main__":
    unittest.main()
