"""2026-12-02 指示書 第1部: Codex の Stop フックの入口(.codex/hooks.json の hooks.Stop から起動)。
本体は ikimonobiyori/codex_hook.py(判定は Claude Code と同じ ikimonobiyori/stop_hook.py)。どんな失敗でも終了コード 0 で通す。"""
import sys
from pathlib import Path

try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from ikimonobiyori import codex_hook
except Exception:                                        # 読み込めないときは通す
    sys.exit(0)

if __name__ == "__main__":
    sys.exit(codex_hook.main_stop())
