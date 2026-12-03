"""2026-12-02 指示書 第1部: ask・guide のコマンドの呼び出しを、データ置き場に 1 行ずつ残す(通信しない)。

Codex の Stop フック(`codex_hook.py`)の判定の方法(イ)が読む: 「利用者の文の時刻のあとに、どのコマンドを、どの順で実行したか」。
会話の記録(`transcript_path`)の形は Codex の文書で「安定した約束ではない」とされているので、記録に頼らずに分かるようにする。
- 書くのは `python -X utf8 -m ikimonobiyori.ask …` / `… .guide …` の入口(`__main__`)からだけ。テストが main() を直接呼んでも書かない。
- 1 行: 始めた時刻(時計。`--now` ではない)・モジュール・引数・終了コード・標準エラーに出た「調べる」などの印(`stop_hook.research_marks`)。
- 出力・終了コードは変えない。書けなくても何もしない(コマンドを止めない)。
語と値は data/ask/final_check.yaml の `stop_hook.call_log`。"""
import json
import sys
from datetime import datetime

from .paths import data_path


def _cfg():
    from . import final_check as FC
    return FC.cfg()["stop_hook"]


class _Tee:
    """標準エラーをそのまま通しながら、印の語が出たかだけを見る(文は残さない)。"""

    def __init__(self, inner, marks):
        self._inner, self._marks, self._tail, self.seen = inner, list(marks), "", []
        self._keep = max([len(m) for m in self._marks] or [0])     # 書き込みの境目で印が切れても見つかるように残す字数

    def write(self, s):
        if isinstance(s, str) and self._marks:
            text = self._tail + s
            for m in self._marks:
                if m in text and m not in self.seen:
                    self.seen.append(m)
            self._tail = text[-self._keep:] if self._keep else ""
        return self._inner.write(s)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def _path(env=None):
    return data_path(_cfg()["call_log"]["file"], env)


def note(module, argv, code, marks, started, env=None):
    """1 行を書き足す(古い行は `call_log.keep` 行まで残す)。失敗しても例外を出さない。"""
    try:
        c = _cfg()["call_log"]
        p = _path(env)
        p.parent.mkdir(parents=True, exist_ok=True)
        row = {"at": started.isoformat(timespec="microseconds"), "module": module, "argv": [str(a) for a in argv],
               "code": code, "marks": list(marks)}
        lines = []
        if p.exists():
            lines = [l for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        lines.append(json.dumps(row, ensure_ascii=False))
        lines = lines[-int(c["keep"]):]
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception:                                    # 記録の失敗でコマンドを止めない
        pass


def read(env=None):
    """書いてある行(古い順)。読めない行は飛ばす。"""
    try:
        text = _path(env).read_text(encoding="utf-8")
    except OSError:
        return []
    rows = []
    for l in text.splitlines():
        try:
            r = json.loads(l)
        except ValueError:
            continue
        if isinstance(r, dict) and isinstance(r.get("at"), str):
            rows.append(r)
    return rows


def run_logged(module, main, argv=None):
    """入口から呼ぶ: main を実行し、呼び出しを 1 行残して、main の終了コードを返す。"""
    argv = list(sys.argv[1:] if argv is None else argv)
    started = datetime.now().astimezone()
    try:
        marks = _cfg().get("research_marks") or []
    except Exception:
        marks = []
    tee = _Tee(sys.stderr, marks)
    old = sys.stderr
    sys.stderr = tee
    code = None
    try:
        code = main(argv)
        return code
    except SystemExit as ex:
        code = ex.code
        raise
    finally:
        sys.stderr = old
        note(module, argv, code if isinstance(code, int) or code is None else 1, tee.seen, started)
