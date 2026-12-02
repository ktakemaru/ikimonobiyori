"""2026-12-02 指示書 第1部: Codex の UserPromptSubmit フックの入口(.codex/hooks.json の hooks.UserPromptSubmit から起動)。
この回の利用者の文と時刻をデータ置き場に残すだけ(標準出力には何も書かない)。本体は ikimonobiyori/codex_hook.py。どんな失敗でも終了コード 0。"""
import sys
from pathlib import Path

try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from ikimonobiyori import codex_hook
except Exception:                                        # 読み込めないときは何もしない
    sys.exit(0)

if __name__ == "__main__":
    sys.exit(codex_hook.main_prompt())
