"""指示書 weekend-page-sections 第5部: Artifact の公開の前のフック(.claude/settings.json の hooks.PreToolUse から起動)。
本体は ikimonobiyori/page_publish_hook.py。読み込めないときは終了コード 0 で通す。"""
import sys
from pathlib import Path

try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from ikimonobiyori import page_publish_hook
except Exception:                                        # 読み込めないときは通す
    sys.exit(0)

if __name__ == "__main__":
    sys.exit(page_publish_hook.main())
