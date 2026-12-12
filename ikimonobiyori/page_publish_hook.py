"""指示書 weekend-page-sections 第5部(2026-12-04): Artifact を公開する前のフック(Claude Code の PreToolUse)。

- 公開(publish_files・publish_version)する中身が、イキモノビヨリの写真つきページ(guide_answer_page の印の meta がある)なら、
  `ask page` が最後に作ったページ(logs/last_guide_page.json の sha256)と同じ中身で、公開前の確かめに通っているときだけ通す。
  手で書き換えたページ・確かめに外れたページは止める(終了コード 2 と理由)。
- 公開済みのページを edit_version で書き換えるのも、書き換えの文にページの部品(写真のカード・箇条)があれば止める。
- 読めない・分からないときは通す(終了コード 0。応答全体を止めない)。通信しない。"""
import hashlib
import json
import sys
from pathlib import Path

PAGE_MARK = '<meta name="generator" content="ikimonobiyori guide-answer-page">'
EDIT_MARKS = ('class="photo"', 'class="place"', 'class="bird"', 'class="park-facts"', 'class="ph ph', PAGE_MARK)   # 2026-12-12: 部品名を photo・place に変えた。公開済みのページは古い名前(bird)のままなので両方を見る


def _cfg():
    from . import guide_answer_page as GAP
    return GAP.sec_cfg()["check"]["hook"]


def _last_page(env=None):
    from . import guide_answer_page as GAP
    try:
        return json.loads(GAP.last_page_path(env).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _contents(tool, ti):
    """→ 公開しようとしている HTML の一覧。"""
    if tool.endswith("publish_version"):
        return [ti.get("content") or ""]
    out = []
    if tool.endswith("publish_files"):
        for f in ti.get("files") or []:
            p = f.get("path")
            if p and str(f.get("as") or "").endswith(".html"):
                try:
                    out.append(Path(p).read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError):
                    continue
    return out


def decide(payload, env=None):
    """→ (止めるか, 理由)。"""
    tool = str(payload.get("tool_name") or "")
    ti = payload.get("tool_input") or {}
    H = _cfg()
    if tool.endswith("edit_version"):
        for e in ti.get("edits") or []:
            if any(m in (e.get("old_text") or "") + (e.get("new_text") or "") for m in EDIT_MARKS):
                return True, H["hand_edit"]
        return False, None
    if not (tool.endswith("publish_files") or tool.endswith("publish_version")):
        return False, None
    for html in _contents(tool, ti):
        if PAGE_MARK not in html:
            continue
        rec = _last_page(env)
        sha = hashlib.sha256(html.encode("utf-8")).hexdigest()
        if not rec or rec.get("sha256") != sha:
            return True, H["not_made"]
        if not (rec.get("check") or {}).get("ok", False):
            return True, H["failed"] + "".join(" " + e.get("text", "") for e in (rec.get("check") or {}).get("errors") or [])
        want = rec.get("title")                          # 指示書 page-layout-20261212 §3-1: Artifact の題はページの題と同じ(題を渡すときだけ見る)
        if ti.get("title") and want and str(ti["title"]).strip() != want:
            return True, H["title_mismatch"].format(title=want)
    return False, None


def main(stdin=None, env=None):
    try:
        payload = json.loads((stdin or sys.stdin).read() or "{}")
        stop, why = decide(payload, env)
    except Exception:                                    # 分からないときは通す
        return 0
    if stop:
        print(why, file=sys.stderr)
        return 2
    return 0
