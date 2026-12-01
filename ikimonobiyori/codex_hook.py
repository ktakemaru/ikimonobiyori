"""2026-12-02 指示書 第1部: 送る前の検査を Codex のフックでも同じに強制する。通信しない。

入口は `.codex/hooks.json` → `.codex/hooks/stop_check.py`(Stop)・`.codex/hooks/prompt_record.py`(UserPromptSubmit)。
判定そのもの(止める条件・理由の文・止める回数の上限)は Claude Code と同じ `stop_hook.decide` / `stop_hook.run_turn` を使う。
違うのは「この回の利用者の文と、使った道具」の知り方だけ:

- (イ) 記録に頼らない方法(先に使う): UserPromptSubmit のフックが、この回の利用者の文と時刻をデータ置き場に残す(`record_prompt`)。
  Stop のフックは、その時刻のあとの ask・guide の呼び出し(`call_log.py` がデータ置き場に残した行)を、道具の呼び出しとして並べる。
  送る文が合格した文・ページの案内の文・出典の文と同じかは、Claude Code と同じくデータ置き場で確かめる(`guide_verify.accepts` など)。
- (ア) 会話の記録(`transcript_path`)を読む方法(利用者の文の記録が無いときだけ): Codex の記録の形(`response_item` の行)を読む。
  形は Codex の文書で「安定した約束ではない」とされている。読めない・形が違うときは通す。
- 止めるときの出力は、必ず `{"decision": "block", "reason": …}`(`stop_hook.codex.output`)。通すときは何も書かない。
- どんな失敗でも終了コード 0 で通す(フックの失敗で応答全体を止めない)。
語と値は data/ask/final_check.yaml の `stop_hook`(共通)と `stop_hook.codex`(Codex だけ)。"""
import json
import shlex
import sys
from datetime import datetime

from . import call_log as CL
from . import stop_hook as SH
from .paths import data_path

NL = "\n"


def cfg():
    return SH.cfg()


def ccfg():
    return SH.cfg()["codex"]


def _when(s):
    try:
        t = datetime.fromisoformat(str(s))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.astimezone()


# ---- (イ) 利用者の文の記録(UserPromptSubmit) ----

def _prompt_path(env=None):
    return data_path(ccfg()["prompt_file"], env)


def _load_prompts(env=None):
    try:
        doc = json.loads(_prompt_path(env).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [r for r in doc if isinstance(r, dict)] if isinstance(doc, list) else []


def is_user_prompt(text, c=None):
    """利用者が打った文として残すか(フックの理由の文・コマンドの記録の類いは残さない)。"""
    c = c or cfg()
    t = (text or "").strip()
    if not t or c["reason_marker"] in t:
        return False
    return not any(t.startswith(p) for p in list(c["not_prompt_prefixes"]) + list(ccfg()["not_prompt_prefixes"]))


def record_prompt(payload, env=None, now=None):
    """UserPromptSubmit の入力(dict) → データ置き場に {session_id, turn_id, at, prompt} を残す(残したら True)。"""
    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or not is_user_prompt(prompt):
        return False
    t = now or datetime.now().astimezone()
    rows = _load_prompts(env)
    rows.append({"session_id": str(payload.get("session_id") or ""), "turn_id": str(payload.get("turn_id") or ""),
                 "at": t.isoformat(timespec="microseconds"), "prompt": prompt.strip()})
    rows = rows[-int(ccfg()["prompt_keep"]):]
    p = _prompt_path(env)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return True


def recorded_prompt(payload, env=None):
    """この回の利用者の文の記録(同じ turn_id があればそれ、なければ同じセッションのいちばん新しいもの)か None。"""
    sid, tid = str(payload.get("session_id") or ""), str(payload.get("turn_id") or "")
    rows = [r for r in _load_prompts(env) if str(r.get("session_id") or "") == sid and _when(r.get("at"))]
    if not rows:
        return None
    same = [r for r in rows if tid and str(r.get("turn_id") or "") == tid]
    return (same or rows)[-1]


def calls_since(at, env=None):
    """時刻 at のあとの ask・guide の呼び出し → stop_hook.decide が読む道具の呼び出しの形(古い順)。"""
    t0 = _when(at)
    out = []
    for r in CL.read(env):
        t = _when(r.get("at"))
        if t0 is None or t is None or t < t0:
            continue
        argv = [str(a) for a in r.get("argv") or []]
        cmd = "python -X utf8 -m " + str(r.get("module") or "") + (" " + " ".join(shlex.quote(a) for a in argv) if argv else "")
        out.append({"name": "exec", "input": {"command": cmd}, "result": " ".join(r.get("marks") or [])})
    return out


def turn_from_records(payload, env=None):
    row = recorded_prompt(payload, env)
    if not row:
        return None
    return {"prompt": row.get("prompt") or "", "calls": calls_since(row.get("at"), env), "via": "records"}


# ---- (ア) Codex の会話の記録(transcript_path)を読む ----

def _read_lines(path):
    """JSONL の行。読めなければ []。圧縮した記録(.zst)は読まない(使ってよいライブラリに無い。AGENTS.md 絶対ルール 9)。"""
    if str(path).endswith(".zst"):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            return f.readlines()
    except Exception:
        return []


def _item_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return NL.join(b.get("text") or "" for b in content if isinstance(b, dict) and isinstance(b.get("text"), str))
    return ""


def _turn_of(p):
    meta = p.get("internal_chat_message_metadata_passthrough") if isinstance(p, dict) else None
    return str((meta or {}).get("turn_id") or "")


def _call_input(p):
    if p.get("type") == "custom_tool_call":
        return {"command": p.get("input") if isinstance(p.get("input"), str) else ""}
    try:
        args = json.loads(p.get("arguments") or "{}")
    except (TypeError, ValueError):
        args = {}
    if not isinstance(args, dict):
        args = {}
    cmd = args.get("command", args.get("cmd"))
    if isinstance(cmd, list):
        cmd = " ".join(str(x) for x in cmd)
    if isinstance(cmd, str):
        args = dict(args, command=cmd)
    return args


def read_codex_turn(lines, turn_id="", c=None):
    """Codex の記録の行 → {prompt, calls}。Codex の形(`response_item` の行)でなければ None。
    この回の利用者の文: turn_id の行の中の最初の利用者の文(無ければ、記録の最後の利用者の文)。道具の呼び出しはその文のあと。"""
    c = c or cfg()
    items = []
    for l in lines:
        l = l.strip() if isinstance(l, str) else ""
        if not l:
            continue
        try:
            e = json.loads(l)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("type") == "response_item" and isinstance(e.get("payload"), dict):
            items.append(e["payload"])
    if not items:
        return None
    prompts = [i for i, p in enumerate(items) if p.get("type") == "message" and p.get("role") == "user"
               and is_user_prompt(_item_text(p.get("content")), c)]
    if not prompts:
        return {"prompt": "", "calls": [], "via": "transcript"}
    in_turn = [i for i in prompts if turn_id and _turn_of(items[i]) == turn_id]
    start = in_turn[0] if in_turn else prompts[-1]
    calls, by_id = [], {}
    research = set(ccfg().get("research_item_types") or [])
    for p in items[start + 1:]:
        t = p.get("type")
        if t in ("function_call", "custom_tool_call"):
            call = {"name": str(p.get("name") or ""), "input": _call_input(p), "result": ""}
            calls.append(call)
            by_id[p.get("call_id")] = call
        elif t in ("function_call_output", "custom_tool_call_output") and p.get("call_id") in by_id:
            out = p.get("output")
            by_id[p["call_id"]]["result"] = out if isinstance(out, str) else _item_text(out)
        elif t in research:
            calls.append({"name": "WebSearch", "input": {}, "result": ""})    # stop_hook.research_tools の「検索」と同じに数える
    return {"prompt": _item_text(items[start].get("content")).strip(), "calls": calls, "via": "transcript"}


def turn_from_transcript(payload):
    tp = payload.get("transcript_path")
    if not isinstance(tp, str) or not tp:
        return None
    lines = _read_lines(tp)
    if not lines:
        return None
    turn = read_codex_turn(lines, str(payload.get("turn_id") or ""))
    return turn if turn and turn["prompt"] else None


# ---- 判定と入口 ----

def turn_for(payload, env=None):
    """(イ) → (ア) の順で、この回の {prompt, calls, via} を決める。どちらも無ければ None(通す)。"""
    return turn_from_records(payload, env) or turn_from_transcript(payload)


def run(payload, *, env=None, now=None):
    """Codex の Stop フックの入力(dict) → 止めるとき {"decision": "block", "reason"}、通すとき None。"""
    turn = turn_for(payload, env)
    if not turn:
        return None
    return SH.run_turn(payload, turn, env=env, now=now)


def _read_payload(stdin):
    raw = stdin.buffer.read().decode("utf-8") if hasattr(stdin, "buffer") else stdin.read()
    payload = json.loads(raw or "{}")
    return payload if isinstance(payload, dict) else None


def main_stop(stdin=None, stdout=None):
    """Stop の入口。止めるときだけ標準出力に JSON を 1 つ書く。どんな失敗でも終了コード 0。"""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    try:
        payload = _read_payload(stdin)
        if payload is None:
            return 0
        out = run(payload)
        if out:
            stdout.write(json.dumps(SH.to_output(out, ccfg().get("output") or "block"), ensure_ascii=False))
            stdout.flush()
    except Exception:                                    # 失敗したら通す
        return 0
    return 0


def main_prompt(stdin=None, stdout=None):
    """UserPromptSubmit の入口。利用者の文を残すだけで、標準出力には何も書かない(書くと Codex が文脈に足す)。終了コードはいつも 0。"""
    stdin = stdin or sys.stdin
    try:
        payload = _read_payload(stdin)
        if payload is not None:
            record_prompt(payload)
    except Exception:
        return 0
    return 0
