"""セットアップの確認(通信しない)。2026-12-02 指示書 第2部。

使い方(リポジトリの直下で):
    python -X utf8 tools/check_setup.py

確かめること: Python の版 / 要るライブラリ(requirements.txt)/ 要るファイル(設定・プロファイル・台帳など)/
標準出力が UTF-8 か / 書き込み先(データ置き場。IKIMONOBIYORI_DATA_DIR が未設定のときは利用者ごとの既定)に書けるか /
送る前の検査のフック(Claude Code・Codex)の設定があるか /
年つきの休園日で過ぎたものがあるか(知らせるだけ。2026-12-26)。
通信はしない。データ置き場には、書けるかを確かめる一時ファイルを作ってすぐ消すだけ(フォルダは作らない)。
終了コード: 0 = 直す項目なし(注意があっても 0)、1 = 直す項目([NG])がある。
"""
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CHECKED_PYTHON = (3, 13)          # README・CI で確かめている版(ほかの版は「注意」。動かないとは決めない)
LIBRARIES = [("yaml", "PyYAML"), ("jsonschema", "jsonschema"), ("requests", "requests"), ("pdfminer", "pdfminer.six")]
FILES = ["AGENTS.md", "requirements.txt", "ikimonobiyori/config.yaml", "ikimonobiyori/profiles", "ikimonobiyori/schemas",
         "ikimonobiyori/data/ask/final_check.yaml", "ikimonobiyori/data/ask/guide_mode.yaml", "ikimonobiyori/data/sources",
         "ikimonobiyori/data/catalog", "docs/guide-mode.md", "docs/guide-voice.md"]
HOOKS = [(".claude/settings.json", "Claude Code の Stop フック"), (".codex/hooks.json", "Codex のフック(使う前に Codex で承認が要る)")]


def writable(path):
    """フォルダ(無ければいちばん近い既存の親)に一時ファイルを作れるか。フォルダは作らない。"""
    target = Path(path)
    while not target.exists() and target != target.parent:
        target = target.parent
    try:
        with tempfile.TemporaryFile(dir=target):
            return True
    except OSError:
        return False


def closed_dates_row(today=None):
    """年つきの休園日で、最後の日を過ぎたもの(ikimonobiyori/closed_dates.py)。過ぎていても「注意」まで(終了コードは変えない)。"""
    try:
        from ikimonobiyori import closed_dates as CD
        hit = CD.expired(today)
    except Exception as ex:                              # 確かめの確かめで、セットアップの確認を止めない
        return ("情報", f"年つきの休園日は確かめられませんでした({type(ex).__name__})", "")
    if not hit:
        return ("OK", "年つきの休園日に、過ぎたものはありません", "")
    return ("注意", f"年つきの休園日で過ぎたものが {len(hit)} 件あります: " + "、".join(dict.fromkeys(r["name"] for r in hit)),
            "12 月に公式ページを読み直してください(python -X utf8 -m ikimonobiyori.closed_dates で一覧。手順は docs/operations.md の「年末年始の休園日の読み直し」)")


def checks(env=None, root=None, version=None, importer=None, encoding=None, today=None):
    """[(状態, 文, 直し方)]。状態は OK / NG / 注意 / 情報。"""
    from ikimonobiyori import paths as P
    e = os.environ if env is None else env
    root = Path(root) if root else ROOT
    version = tuple(version or sys.version_info[:2])
    importer = importer or importlib.import_module
    out = []
    v = f"{version[0]}.{version[1]}"
    if version[:2] == CHECKED_PYTHON:
        out.append(("OK", f"Python {v}(確かめている版)", ""))
    else:
        out.append(("注意", f"Python {v}: 確かめているのは {CHECKED_PYTHON[0]}.{CHECKED_PYTHON[1]} だけ", "動かないときは Python 3.13 を入れてください"))
    for mod, pkg in LIBRARIES:
        try:
            importer(mod)
            out.append(("OK", f"ライブラリ {pkg}", ""))
        except ImportError:
            out.append(("NG", f"ライブラリ {pkg} がありません", "python -m pip install -r requirements.txt(PyPI へ通信します。確かめてから許可してください)"))
    for rel in FILES:
        p = root / rel
        out.append(("OK", f"ファイル {rel}", "") if p.exists() else ("NG", f"ファイル {rel} がありません", "clone をやり直してください"))
    enc = (encoding if encoding is not None else (getattr(sys.stdout, "encoding", None) or "")).lower().replace("-", "")
    out.append(("OK", "標準出力は UTF-8", "") if enc == "utf8" else
               ("注意", f"標準出力が {enc or '不明'}", "python に -X utf8 を付けてください(日本語の文字化けを避ける)"))
    d = P.data_dir(e)
    if (e.get(P.ENV_DATA_DIR) or "").strip():
        out.append(("情報", f"データ置き場: {d}({P.ENV_DATA_DIR} で指定)", ""))
    else:
        out.append(("情報", f"データ置き場: {d}({P.ENV_DATA_DIR} が未設定なので、利用者ごとの既定の場所)", ""))
    out.append(("情報", "データ置き場はもうあります" if d.exists() else "データ置き場はまだありません(最初の実行で作られます)", ""))
    out.append(("OK", "データ置き場に書き込めます", "") if writable(d) else
               ("NG", "データ置き場に書き込めません", f"{P.ENV_DATA_DIR} に書き込めるフォルダを指定してください"))
    for rel, what in HOOKS:
        p = root / rel
        try:
            json.loads(p.read_text(encoding="utf-8"))
            out.append(("OK", f"{what}: {rel}", ""))
        except (OSError, ValueError):
            out.append(("注意", f"{what}: {rel} が読めません", "送る前の検査は docs/guide-mode.md §4 の手順で守ってください"))
    out.append(closed_dates_row(today))
    return out


def run(env=None, root=None, out=None, **kw):
    out = out or sys.stdout
    rows = checks(env, root, **kw)
    for status, msg, fix in rows:
        out.write(f"[{status}] {msg}\n")
        if fix and status in ("NG", "注意"):
            out.write(f"      -> {fix}\n")
    ng = sum(1 for s, _, _ in rows if s == "NG")
    out.write("セットアップは問題ありません(通信はしていません)\n" if ng == 0 else f"直す項目が {ng} 件あります\n")
    return 0 if ng == 0 else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")         # この確かめ自身が文字化けで落ちないように
    sys.exit(run())
