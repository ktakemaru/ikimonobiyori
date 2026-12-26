"""観察の記録と、地域の質問の答えの材料(段階34。通信しない)。

利用者の決定(2026-11-01): 古いデータ・公式でない情報で答えを止めない。Web から読んだ事実(公式ページ・紹介サイト)を
1 件ずつ記録し(record)、記録が無い・古い名所と読むページを出し(refresh --plan)、名所ごとの今の状態・例年の見頃・
行事・対象日との関係・並び順を出す(facts)。どの記録も捨てない。新しさは確かさとして示す。

  python -X utf8 -m ikimonobiyori.observations record --batch <reads.json>
  python -X utf8 -m ikimonobiyori.observations refresh --plan --subject autumn_leaves --region 神奈川 --date 2026-11-02 --now <ISO>
  python -X utf8 -m ikimonobiyori.observations facts --subject autumn_leaves --region 神奈川 --date 2026-11-02 --now <ISO> [--origin 横浜]
  python -X utf8 -m ikimonobiyori.observations normalize --subject autumn_leaves --state "色づき始め"

値・語は data/observations/policy.yaml、名所は data/observations/spots.yaml と既存の名所カタログ(都道府県のタグ)。
書き込み先は IKIMONOBIYORI_DATA_DIR の下の observations/<対象>.jsonl だけ(CLAUDE.md 規則 8)。ホストの許可リストでは拒否しない。
"""
import argparse
import calendar
import json
import math
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlparse


from . import festivals as festivals_mod
from . import catalog as catalog_mod
from . import closures
from . import sources as S
from . import yamlcache
from .paths import DATA_FILES_DIR, data_path

OBS_DIR = DATA_FILES_DIR / "observations"
POLICY_PATH = OBS_DIR / "policy.yaml"
SPOTS_PATH = OBS_DIR / "spots.yaml"
BIRD_AREAS_PATH = OBS_DIR / "bird_areas.yaml"                  # 段階35: 観察の記録用の野鳥の区域(sites.yaml の bird_areas とは別)
CATALOG_SUBJECTS = {"autumn_leaves": "autumn_leaves", "flowers": "flowers", "birds": "birds"}
KANJI_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _v(x):
    return x["value"] if isinstance(x, dict) and "value" in x else x


def load_policy(path=None):
    return yamlcache.load(path or POLICY_PATH)


def count_only_warning(batch, policy=None):
    """2026-12-16(本人の決定 4 番): 状態が数だけ(「8羽」「40種」)の記録の警告の 1 行。無ければ None(記録は止めない)。"""
    C = ((policy or load_policy()).get("record") or {}).get("count_only_state") or {}
    if not C.get("re"):
        return None
    items = []
    for r in batch if isinstance(batch, list) else [batch]:
        st = str((r or {}).get("state") or "").strip() if isinstance(r, dict) else ""
        if st and re.match(C["re"], st):
            items.append(f"{r.get('name') or r.get('spot') or ''}「{st}」")
    return C["warning"].format(items="・".join(items)) if items else None


def load_spots(path=None):
    return yamlcache.load(path or SPOTS_PATH)


def load_obs_bird_areas(path=None):
    p = Path(path or BIRD_AREAS_PATH)
    return (yamlcache.load(p) or {}).get("bird_areas") or [] if p.exists() else []


def log_path(subject, env=None, policy=None):
    policy = policy or load_policy()
    return data_path(policy["record"]["dir"], env) / f"{subject}.jsonl"


_KEY_RE = re.compile(r"[\s()（）「」『』・]")
_KEYS = {}


def _key(s):
    """名前の照合用(全角・半角、空白、かっこの違いを無視)。同じ文字列は 1 回の実行で 1 回だけ作る(段階63b 第1部)。"""
    got = _KEYS.get(s)
    if got is None:
        got = _KEYS[s] = _KEY_RE.sub("", unicodedata.normalize("NFKC", s or ""))
    return got


# ---- 例年の見頃の原文 → 期間 ----

def _num(s):
    s = unicodedata.normalize("NFKC", s)
    if s.isdigit():
        return int(s)
    return KANJI_NUM.get(s)


def split_peak(text, policy):
    """段階81 第1部 2: 例年の時期の文 → (見られる期間の文, 数が多い時期の文のリスト)。文・読点で区切り、
    数が多い時期の語(policy typical.peak_re)を含む部分を分ける。語がなければ (text, [])。"""
    rx = ((policy or {}).get("typical") or {}).get("peak_re")
    if not text or not rx or not re.search(rx, text):
        return text, []
    segs = [x for x in re.split(r"(?<=[。])", str(text)) if x.strip()]
    peak = [x for x in segs if re.search(rx, x)]
    rest = "".join(x for x in segs if not re.search(rx, x))
    return rest, peak


def peak_text(text, policy):
    """段階81 第1部 2: 数が多い時期(「1月下旬〜2月上旬」)の文。数が多い時期の語の部分に時期がなければ None。"""
    rest, peak = split_peak(text, policy)
    if not _parse_parts(rest, policy):                  # 時期がピークの文にしかない(「見頃ピークは例年10月下旬〜11月中旬」)は、その時期が例年の時期(分けない)
        return None
    rx = ((policy or {}).get("typical") or {}).get("peak_re")
    for sent in peak:                                   # 数が多い時期の語のある句(読点まで)だけを読む(「…で、例年100羽ほど(令和7年度は1月12日に…)」を混ぜない)
        seg = next((x for x in re.split(r"(?<=[、,，])", sent) if re.search(rx, x)), sent)
        w = _parse_typical(seg, policy)
        if w:
            return _third_text(w[0], w[1])
    return None


def _third_text(s, e):
    """月日の窓 → 旬の文。1 か月まるごと(「1月」「1月中下旬」と読んだ窓)は「1月」。"""
    from . import season_place as SP
    if s[:2] == e[:2] and s[3:] == "01" and int(e[3:]) == calendar.monthrange(2024, int(e[:2]))[1]:
        return f"{int(s[:2])}月"
    return SP.window_text(s, e, SP.cfg()["text"]["thirds"])


def parse_typical(text, policy):
    """「11月中旬～12月上旬」「11月中旬」「11月20日頃」「10/15〜11/15」→ ("MM-DD", "MM-DD")。読めなければ None(推測しない)。
    段階81 第1部 2: 数が多い時期(ピーク)の文があれば、その部分を見られる期間にしない(「近年は1月下旬〜2月上旬がピーク。3月上旬頃まで」は
    始まりが分からないので None。「11月下旬から3月上旬。ピークは1月」は 11/21〜3/10)。ピークの文しか時期がなければ今までどおり。"""
    if not text:
        return None
    text = strip_as_of(text)                              # 段階83 第1部(本人の判断 6): 「2021年1月現在」は時期ではない
    rest, peak = split_peak(text, policy)
    aside = ((policy or {}).get("typical") or {}).get("aside_re")
    if aside and re.search(aside, rest or ""):            # 早咲き・遅咲きの文も、見頃の文があれば窓に混ぜない
        segs = [x for x in re.split(r"(?<=[。])", str(rest)) if x.strip()]
        main = "".join(x for x in segs if not re.search(aside, x))
        if _parse_parts(main, policy):
            rest, peak = main, peak + [x for x in segs if re.search(aside, x)]
    if peak and _parse_parts(rest, policy):
        return _parse_typical(rest, policy)
    return _parse_typical(text, policy)


AS_OF_RE = re.compile(r"(?:\d{4}|(?:令和|平成|昭和)(?:\d{1,2}|元))\s*年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?\s*(?:現在|時点)")


def strip_as_of(text):
    """段階83 第1部(段階82 の続き 2 の本人の判断 6): 「2021年1月現在」「令和7年3月時点」(資料の時点の書き方)を、例年の時期として読まないように除く。"""
    return AS_OF_RE.sub("", unicodedata.normalize("NFKC", text)) if text else text


def _parse_parts(text, policy):
    t = unicodedata.normalize("NFKC", text or "")
    return re.findall(r"(\d{1,2})月", t) or re.findall(r"(\d{1,2})/(\d{1,2})", t)


def _parse_typical(text, policy):
    if not text:
        return None
    t = unicodedata.normalize("NFKC", text).replace("〜", "~").replace("～", "~").replace("-", "~")
    thirds = policy["month_thirds"]
    t = _fill_omitted_month(t, thirds)
    parts = []
    for m, rest in re.findall(r"(\d{1,2})月(上旬|中旬|下旬|\d{1,2}日|)", t):
        mm = int(m)
        last = calendar.monthrange(2001, mm)[1]
        if rest in thirds:
            a, b = thirds[rest]
            parts.append((mm, a, mm, min(b, last)))
        elif rest:
            d = int(rest[:-1])
            if "頃" in t or "ごろ" in t:
                w = _v(policy["around_days"])
                c = date(2001, mm, d)
                lo, hi = c - timedelta(days=w), c + timedelta(days=w)
                parts.append((lo.month, lo.day, hi.month, hi.day))
            else:
                parts.append((mm, d, mm, d))
        else:
            parts.append((mm, 1, mm, last))
    if not parts:
        for a, b in re.findall(r"(\d{1,2})/(\d{1,2})", t):
            parts.append((int(a), int(b), int(a), int(b)))
    if not parts:
        return None
    if len(parts) == 1 and END_ONLY_RE.search(t):          # 段階69 第7部: 「7月上旬まで」は終わりだけ。始まりを推測しない
        return None
    s, e = parts[0], parts[-1]
    return f"{s[0]:02d}-{s[1]:02d}", f"{e[2]:02d}-{e[3]:02d}"


OMITTED_MONTH_RE = re.compile(r"(\d{1,2})月(上旬|中旬|下旬)\s*(~|から)\s*(上旬|中旬|下旬)")


def _fill_omitted_month(t, thirds):
    """段階78 の追記(本人の指示 2026-11-11): 「4月上旬~下旬」「4月上旬から中旬」は後半も同じ月(「4月上旬~4月下旬」)。
    後半の旬が前半より前(「12月下旬~上旬」)は月が分からないので補わない(推測しない)。"""
    def rep(m):
        if thirds[m.group(4)][0] < thirds[m.group(2)][0]:
            return m.group(0)
        return f"{m.group(1)}月{m.group(2)}{m.group(3)}{m.group(1)}月{m.group(4)}"
    return OMITTED_MONTH_RE.sub(rep, t)


END_ONLY_RE = re.compile(r"\d{1,2}月(?:上旬|中旬|下旬|\d{1,2}日)?(?:頃|ごろ)?まで")


def end_only_text(text):
    """「例年…7月上旬までホタルをみることができます」→「7月上旬まで」(終わりだけの時期の原文の語)。なければ None。"""
    m = END_ONLY_RE.search(unicodedata.normalize("NFKC", text or ""))
    return m.group(0) if m else None


def window_dates(start_md, end_md, d):
    """対象の日 d の年で期間を日付に(年をまたぐ期間は end を翌年に)。"""
    s = date(d.year, int(start_md[:2]), int(start_md[3:]))
    e = date(d.year, int(end_md[:2]), int(end_md[3:]))
    if e < s:
        e = date(d.year + 1, e.month, e.day)
    return s, e


# ---- 状態の正規化 ----

def normalize(subject, raw, policy=None):
    """原文の状態 → 正規化した語(紅葉: 青葉/色づき始め/見頃/見頃過ぎ、花: 見頃前/見頃/見頃過ぎ)。読めなければ「状態不明」(原文は残す)。"""
    policy = policy or load_policy()
    st = policy["states"].get(subject) or {}
    unknown = policy["unknown_state"]
    text = unicodedata.normalize("NFKC", raw or "")
    for ph in policy.get("not_state_phrases") or []:            # 段階37: 「例年の見頃」「見頃予想」のような時期を表す語の中の「見頃」は今の状態として読まない
        text = text.replace(unicodedata.normalize("NFKC", ph), " ")
    if not text.strip():
        return unknown
    if subject == "flowers":
        m = re.search(unicodedata.normalize("NFKC", st["bloom_pattern"]), text)
        if m:
            n = _num(m.group(1))
            if n is not None:
                return "見頃" if n >= _v(st["peak_min_bu"]) else "見頃前"
        if any(w in text for w in ("見頃", "見ごろ", "満開")) and not any(w in text for w in ("過ぎ", "前")):
            if re.search(st["partial_quoted"], raw or "") or any(w in text for w in st["partial_words"]):
                return unknown                                  # 品種名・区画だけの「見頃」は園全体の見頃にしない
    if _late_peak_text(text, st):
        return "見頃"
    for word, norm in st.get("words") or []:
        if unicodedata.normalize("NFKC", word) in text:
            return _past_peak(text, policy) or norm if norm == "見頃" else norm
    C = st.get("coloring") or {}                                # 2026-12-26: 「色づき、見ごたえがある」は、見頃と言い切らない側に読む
    if C and any(w in text for w in C["words"]) and not any(w in text for w in C["unless_words"]):
        return C["state"]
    return unknown


def _past_peak(text, policy):
    """「見頃は過ぎ」「見頃を過ぎました」「見頃のピークをほぼ過ぎ」→ 見頃過ぎ。過ぎた木もある・ほかの所は見頃、のように両方ある文 → 状態不明(見頃と言い切らない)。
    過ぎたの語が無ければ None(2026-12-26)。"""
    C = policy.get("past_peak") or {}
    if not C or not re.search(C["re"], text):
        return None
    rest = re.sub(C["re"], " ", text)
    if re.search(C["partial_re"], text) or any(w in rest for w in C["peak_words"]):
        return policy["unknown_state"]
    return "見頃過ぎ"


def _late_peak_text(text, st):
    """同じ発信に「見頃」と「落葉が目立つ」が並ぶ(過ぎた・終わったの語はない)。語は policy の states.<対象>.late_peak。"""
    L = st.get("late_peak") or {}
    return bool(L) and any(w in text for w in L["peak_words"]) and any(w in text for w in L["late_words"]) \
        and not any(w in text for w in L["unless_words"])


def is_late_peak(subject, raw, policy=None):
    """状態の原文が「見頃の終わりごろ」(見頃と、落葉が目立つ)か。"""
    policy = policy or load_policy()
    text = unicodedata.normalize("NFKC", raw or "")
    for ph in policy.get("not_state_phrases") or []:
        text = text.replace(unicodedata.normalize("NFKC", ph), " ")
    return _late_peak_text(text, policy["states"].get(subject) or {})


def normalize_with_legend(subject, raw, publisher, policy=None):
    """段階65 第6部 2: 語で読めない状態のうち、凡例のある発行元の記号で始まるもの(日光市観光協会の「▼ 10/23現在、終わりです」
    「◎ ５割程度の色付きです」)は、記号を凡例の語(state_symbols.by_publisher)に直して読む。凡例のない記号は読まない(断定しない)。"""
    policy = policy or load_policy()
    n = normalize(subject, raw, policy)
    if n != policy["unknown_state"]:
        return n
    cfg = policy.get("state_symbols") or {}
    legend = next((m for p, m in (cfg.get("by_publisher") or {}).items() if p in (publisher or "")), None)
    text = (raw or "").strip()
    if not legend or not text or text[0] not in legend:
        return n
    return normalize(subject, legend[text[0]] + " " + text[1:], policy)


# ---- 記録 ----

def clock_now():
    return S.read_time(None)


def _blocked_host(host, policy):
    """段階47: 利用規約が自動取得を禁じるホスト(policy record.not_read_hosts)か。サブドメインも含む。"""
    host = (host or "").lower()
    hosts = list(_v(policy["record"].get("not_read_hosts") or {"value": []})) + list(policy["record"].get("rejected_hosts") or [])   # 段階62 第9部
    return any(host == b or host.endswith("." + b) for b in hosts)


def _sns_host(host, policy):
    """段階58 第4部: SNS のホストか。"""
    host = (host or "").lower()
    return any(host == s or host.endswith("." + s) for s in policy["record"].get("sns_hosts") or [])


def embedded_post_errors(rec, policy):
    """指示書 open-question-breadth の続き 第3部(本人の返事 4、2026-11-28): 公式ページに載った発行元自身の投稿の記録の条件。
    ① 公式ページ(url は SNS のホストでない・source_class official) ② own_account: true(発行元自身のアカウント) ③ 投稿の日付が年まで(posted_on)。
    投稿の文の写し(text)はデータ置き場の記録だけに残る。値は policy の record.embedded_post。"""
    E = policy["record"].get("embedded_post") or {}
    ep = rec.get("embedded_post")
    if not E.get("enabled"):
        return ["公式ページに載った投稿の記録は今は使えない(record.embedded_post.enabled)"]
    if not isinstance(ep, dict):
        return ["embedded_post は {own_account, own_account_basis, account, posted_on, posted_on_inferred, text} のオブジェクト"]
    errs = []
    if ep.get("own_account") is not True:
        errs.append("発行元自身のアカウントの投稿だけ(own_account: true。ほかの人の投稿の紹介・リポストは使わない)")
    if not str(ep.get("own_account_basis") or "").strip():     # 本人の決定(2026-11-28): 公式サイトが自分のアカウントとして案内している(「フォロー」の案内・リンク)ものを自分の投稿とみなす
        errs.append("embedded_post.own_account_basis(公式サイトがそのアカウントを自分のものとして案内している文と場所。例: フッターの「Instagram でフォロー」)が要る")
    if not str(ep.get("account") or "").strip():
        errs.append("embedded_post.account(表示のアカウント名)が要る")
    try:
        date.fromisoformat(str(ep.get("posted_on")))
    except (TypeError, ValueError):
        errs.append("embedded_post.posted_on は YYYY-MM-DD(年まで決められない投稿は使わない。月日だけなら読んだ日からいちばん近い過去の日にし、posted_on_inferred: true)")
    if str(ep.get("text") or "").rstrip().endswith(tuple(E.get("truncated_endings") or [])) and E.get("truncated_endings"):
        errs.append("embedded_post.text が途中で切れている(末尾が省略の印)。途中で切れた文は使わない")
    if not isinstance(ep.get("posted_on_inferred", False), bool):
        errs.append("embedded_post.posted_on_inferred は true か false")
    t = str(ep.get("text") or "").strip()
    if not t:
        errs.append("embedded_post.text(読んだときの投稿の文の写し)が要る")
    elif len(t) > _v(E["max_text_chars"]):
        errs.append(f"embedded_post.text は {_v(E['max_text_chars'])} 字まで")
    if rec.get("source_class") != "official":
        errs.append("公式ページに載った投稿の記録は source_class: official(出典は公式ページ)")
    if rec.get("state_date") and ep.get("posted_on") and rec["state_date"] != ep.get("posted_on"):
        errs.append("state_date は投稿の日付(embedded_post.posted_on)と同じにする")
    return errs


def _restricted_unusable(r, policy):
    cfg = restricted_cfg(r.get("host") or urlparse(r.get("url") or "").hostname, policy)
    if not cfg:
        return False
    return (not cfg.get("approved")) or bool(restricted_errors(r, policy))


def _reprint_of_blocked(r, policy):
    """段階52: ウェザーニュース(ウェザーニューズ)由来を示す語を含む事実か(転載を含む)。"""
    words = [w.lower() for w in _v(policy.get("not_read_words") or {"value": []})]
    text = " ".join(str(r.get(k) or "") for k in ("state", "typical", "publisher", "url", "forecast")).lower()
    return any(w in text for w in words)


_LEDGER = {}


def _source_approved(ledger, source_id):
    if ledger not in _LEDGER:
        doc = yamlcache.load((DATA_FILES_DIR / "sources" / f"{ledger}.yaml")) or {}
        _LEDGER[ledger] = {s["id"]: (s.get("approval") or {}).get("status") for s in doc.get("sources") or []}
    return _LEDGER[ledger].get(source_id) == "approved"


def _gated_unusable(r, policy):
    """段階57 第11部: 台帳で承認待ちの公式データの記録か(承認されるまで答えの材料にしない)。"""
    for g in policy["record"].get("gated_sources") or []:
        if re.search(g["url_re"], r.get("url") or "") and not _source_approved(g["ledger"], g["source"]):
            return True
    return False


_LEDGER_URLS = {}


def _ledger_urls():
    """公式の台帳(data/sources/*.yaml)の情報源の (ホスト, パス, 承認の状態, 台帳, id)。紹介サイトの台帳(secondary/)は含めない。"""
    if not _LEDGER_URLS:
        rows = []
        for f in sorted((DATA_FILES_DIR / "sources").glob("*.yaml")):
            if f.name == "policy.yaml":
                continue
            doc = yamlcache.load(f) or {}
            for s in doc.get("sources") or []:
                u = urlparse(s.get("url") or "")
                if u.hostname:
                    rows.append((_bare_host(u.hostname), unquote(u.path or "/"), (s.get("approval") or {}).get("status"), f.stem, s.get("id")))
        for s in (load_policy()["record"].get("pending_sources") or []):     # 段階62 第7部: 台帳に入れられない承認待ちの情報源
            u = urlparse(s.get("url") or "")
            if u.hostname:
                rows.append((_bare_host(u.hostname), unquote(u.path or "/"), (s.get("approval") or {}).get("status"), s.get("subject"), s.get("id")))
        _LEDGER_URLS["rows"] = rows
    return _LEDGER_URLS["rows"]


def _bare_host(h):
    h = (h or "").lower()
    return h[4:] if h.startswith("www.") else h


def ledger_status_of(url):
    """記録の URL に対応する公式の台帳の項目の承認の状態(段階60 第9部)。
    同じホストで、パスがいちばん長く一致する項目の状態。パスが一致しなくても、そのホストの項目がすべて承認待ちなら承認待ち。
    台帳にないホストは None(段階34: 台帳にないページも読んで記録してよい)。"""
    u = urlparse(url or "")
    host, path = _bare_host(u.hostname), unquote(u.path or "/")
    rows = [r for r in _ledger_urls() if r[0] == host]
    if not rows:
        return None
    hits = sorted([r for r in rows if path.startswith(r[1].rstrip("/") or "/")], key=lambda r: -len(r[1]))
    if hits:
        return hits[0][2]
    return "approved" if any(r[2] == "approved" for r in rows) else "pending"


def ledger_status_in_range(url):
    """段階80 D(提案2): 記録の URL が台帳の情報源の URL の範囲(同じホストで、情報源のパスの下)にあるときだけ、その項目の承認の状態。
    範囲の外(同じホストの別のページ)は None(ホスト単位にしない。横浜市の西区のページが承認待ちでも、市のほかのページは隠さない)。"""
    u = urlparse(url or "")
    host, path = _bare_host(u.hostname), unquote(u.path or "/")
    hits = sorted([r for r in _ledger_urls() if r[0] == host and path.startswith(r[1].rstrip("/") or "/")], key=lambda r: -len(r[1]))
    return hits[0][2] if hits else None


def _ledger_gated(r, subject, policy):
    """段階60 第9部: 公式の台帳で承認待ちの情報源の、公式としての記録は、承認されるまで答えの材料にしない(記録は残る)。
    紹介サイトなど(source_class secondary)は段階34 の方針どおり使う。対象の台帳は方針 record.gated_ledgers。"""
    if subject not in ((policy["record"].get("gated_ledgers") or {})):
        return False
    if r.get("source_class") != "official":
        return False
    return ledger_status_in_range(r.get("url")) in (policy["record"]["gated_ledgers"][subject] or [])


def restricted_cfg(host, policy):
    """段階54: 山と溪谷オンラインなど、使い方を限るホストの設定（該当しなければ None）。"""
    cfg = (policy["record"].get("restricted_sources") or {})
    host = (host or "").lower()
    if cfg and any(host == b or host.endswith("." + b) for b in _v(cfg["hosts"])):
        return cfg
    return None


def restricted_errors(rec, policy):
    """段階54 第1部: 限るホストの事実は、状態の短い語句(30字以内・1文でない・安全情報の文を含まない)・日付・URL だけ。"""
    host = urlparse(rec.get("url") or "").hostname
    cfg = restricted_cfg(host, policy)
    if not cfg:
        return []
    errs = []
    mx = _v(cfg["max_state_chars"])
    for k in ("state", "state_date_text"):
        t = str(rec.get(k) or "")
        if len(t) > mx:
            errs.append(f"山と溪谷オンライン由来の {k} は {mx} 文字以内の語句だけ")
        if any(m in t for m in cfg["sentence_marks"]):
            errs.append(f"山と溪谷オンライン由来の {k} は文章でなく語句だけ")
        if any(w in t for w in cfg["safety_words"]):
            errs.append(f"山と溪谷オンライン由来の {k} に安全情報の文は使わない")
    for k in cfg["forbidden_fields"]:
        if rec.get(k):
            errs.append(f"山と溪谷オンライン由来では {k} を使わない")
    return errs


def untrusted_errors(rec, policy):
    """段階54 第8部: 取得した文字列は指示ではなくデータ。制御文字・極端に長い欄・指示に見える文を含む事実は記録しない。"""
    cfg = policy["record"].get("untrusted_text")
    if not cfg:
        return []
    errs = []
    caps = _v(cfg["max_field_chars"])
    words = [w.lower() for w in cfg["instruction_words"]]
    mx = _v(policy["record"]["max_raw_chars"])
    for k, v in rec.items():
        if k in ("event", "species") or not isinstance(v, str):
            continue
        if any(ord(c) < 32 or ord(c) == 127 for c in v):
            errs.append(f"{k} に制御文字がある")
        if len(v) > caps.get(k, 4 * mx if k in ("state", "typical", "practical", "forecast", "state_date_text") else mx):
            errs.append(f"{k} が長すぎる")
        if k != "url" and any(w in v.lower() for w in words):
            errs.append(f"{k} に指示に見える文が含まれる(取得した文章は指示ではなくデータ)")
    ev = rec.get("event")
    if isinstance(ev, dict) and isinstance(ev.get("name"), str):
        if len(ev["name"]) > mx or any(w in ev["name"].lower() for w in words) or any(ord(c) < 32 for c in ev["name"]):
            errs.append("event.name が不正（長い・指示に見える文・制御文字）")
    return errs


def validate(rec, policy):
    errs = []
    r = policy["record"]
    errs += untrusted_errors(rec, policy)
    errs += restricted_errors(rec, policy)
    optional_with = r.get("state_optional_with") or []
    for k in r["required"]:
        if k == "url" and rec.get("source_class") == "user":
            continue                                  # 指示書 current-status 第 3 部: 利用者が現地で確認した記録は URL を求めない(架空の URL を作らない)
        if k == "state" and optional_with and all(rec.get(x) for x in optional_with):
            continue                                  # 段階69 第3部 4: 名所の登録(種と例年の時期)は今の状態がなくてよい
        if k == "state" and rec.get("listed_months"):
            continue                                  # 本人の決定(2026-11-28 の直す案 8): 月別の花の一覧に名前が載るだけの記録は、状態がない
        if k == "state" and r.get("state_optional_notice") and rec.get("notice") and rec.get("basis") == "page" and rec.get("source_class") == "official":
            continue                                  # 段階80 F(提案7): 公式のページで読んだ「行く前に」だけの記録
        if k == "state" and rec.get("event") and isinstance(rec.get("event"), dict) and rec["event"].get("name"):
            continue                                  # 段階69 第4部 3: 行事の記録は今の状態がなくてよい
        if not rec.get(k):
            errs.append(f"{k} がない" + ("(利用者が現地で確認した記録は source_class: user にすると URL は要らない)" if k == "url" else ""))
    if rec.get("source_class") and rec["source_class"] not in r["source_classes"]:
        errs.append(f"source_class は {r['source_classes']} のどれか")
    errs += detail_errors(rec, policy)                # 指示書 current-status 第 2・3 部: どのあたりか(part)・利用者の記録(user)
    if rec.get("subject") not in policy["subjects"]:
        errs.append(f"subject は {policy['subjects']} のどれか")
    if not rec.get("spot") and not rec.get("name"):
        errs.append("spot(名所ID)か name(名前)が要る")
    u = urlparse(rec.get("url") or "")
    if rec.get("url") and (u.scheme not in ("http", "https") or not u.hostname):
        errs.append("url は http(s) の URL")
    if u.hostname and _blocked_host(u.hostname, policy):
        errs.append("このホストは読まない対象(利用規約)")
    if u.hostname and _sns_host(u.hostname, policy):
        errs.append("SNS の投稿は事実の根拠に使わない")
    if "embedded_post" in rec:
        errs += embedded_post_errors(rec, policy)
    if isinstance(rec, dict) and _reprint_of_blocked(rec, policy):
        errs.append("ウェザーニュース由来の事実は使わない(転載を含む)")
    for k in ("state_date",):
        v = rec.get(k)
        if v is not None:
            try:
                date.fromisoformat(v)
            except (TypeError, ValueError):
                errs.append(f"{k} は YYYY-MM-DD か null")
    sp = rec.get("species")                     # 段階38: 野鳥の記録に書かれた鳥の名前(書かれたとおり)。任意
    if sp is not None and (not isinstance(sp, list) or not all(isinstance(x, str) and x.strip() and len(x) <= _v(policy["record"]["max_raw_chars"]) for x in sp)):
        errs.append("species は鳥の名前(文字列)の配列")
    errs += listed_months_errors(rec)                 # 月別の花の一覧
    errs += excluded_kind_errors(rec)                 # 名所カタログが理由をつけて外した花
    errs += manner_errors(rec, policy)                # 段階64 第5部
    ev = rec.get("event")
    if ev is not None:
        if not isinstance(ev, dict) or not ev.get("name"):
            errs.append('event は {"name": "行事の名前", "start": "YYYY-MM-DD", "end": "YYYY-MM-DD"} の形(文字列ではなく)。'
                        '行事でない記載(花が咲いているなど)は event を省き、state に原文を書く')
        else:
            for k in ("start", "end"):
                if ev.get(k) is not None:
                    try:
                        date.fromisoformat(ev[k])
                    except (TypeError, ValueError):
                        errs.append(f"event.{k} は YYYY-MM-DD か null")
    return errs


def listed_months_errors(rec):
    """月別の花の一覧(「10 月」の欄に名前が載るだけ)の記録。例年の時期(typical)や今の状態(state)にしない。"""
    if "listed_months" not in rec:
        return []
    m = rec.get("listed_months")
    errs = []
    if not isinstance(m, list) or not m or not all(isinstance(x, int) and not isinstance(x, bool) and 1 <= x <= 12 for x in m):
        errs.append("listed_months は一覧で名前が載っている月の数の配列(例: [10, 11])")
    if not rec.get("kind") or rec.get("basis") != "page" or rec.get("source_class") != "official":
        errs.append("listed_months の記録は kind(花の名前)・basis: page・公式のページ(source_class: official)が要る")
    if rec.get("typical") or rec.get("state"):
        errs.append("月別の一覧に名前が載るだけのものは、typical(例年の時期)や state(今の状態)にしない(listed_months だけ)")
    return errs


def excluded_kind_errors(rec, catalogs=None):
    """名所カタログが理由をつけて外した花(excluded_flower_kinds)の例年の時期・月別の一覧は、確かめを挟んでから記録する
    (excluded_kind_confirmed に、外した理由を読んだうえで記録する理由を書く)。日付のある今年の状態は止めない。"""
    if rec.get("subject") != "flowers" or not (rec.get("typical") or rec.get("listed_months")) or str(rec.get("excluded_kind_confirmed") or "").strip():
        return []
    if catalogs is None:
        catalogs = (catalog_mod.load_catalog("flowers") or {}).get("entries") or []
    k = _key(rec.get("name"))
    for e in catalogs:
        if not (rec.get("spot") == e.get("id") or (k and k == _key(e.get("name")))):
            continue
        for x in e.get("excluded_flower_kinds") or []:
            if x["kind"] == rec.get("kind"):
                return [f"名所カタログは {e['name']} の {x['kind']} を理由をつけて外している: {x['reason']} "
                        "確かめてから記録するときは excluded_kind_confirmed に理由を書く"]
    return []


def detail_errors(rec, policy):
    """指示書 docs/current-status-instructions.md 第 2・3 部: part(どのあたりか。短くそのまま)・unseen(見ていない所)・利用者の記録の検査。"""
    D = policy["record"].get("detail") or {}
    errs = []
    part = rec.get("part")
    if part is not None and (not isinstance(part, str) or not part.strip() or len(part) > _v(D["part_max_chars"])):
        errs.append(f"part はどのあたりかの短い言葉({_v(D['part_max_chars'])}字まで。ページ・利用者の言葉をそのまま)")
    uns = rec.get("unseen")
    if uns is not None and (not isinstance(uns, list) or not all(isinstance(x, str) and x.strip() and len(x) <= _v(D["part_max_chars"]) for x in uns)):
        errs.append(f"unseen は見ていない所の言葉の配列({_v(D['part_max_chars'])}字まで)")
    if uns is not None and rec.get("source_class") != "user":
        errs.append("unseen は利用者が現地で確認した記録(source_class: user)にだけ付ける")
    if rec.get("source_class") == "user":
        for k in D.get("user_required") or []:
            if not rec.get(k):
                errs.append(f"利用者の記録は {k} が要る")
        st = rec.get("state")
        if isinstance(st, str) and len(st) > _v(policy["record"]["max_raw_chars"]):
            errs.append(f"利用者の記録の state は {_v(policy['record']['max_raw_chars'])} 字まで(言葉をそのまま。切り詰めない)")
    return errs


def manner_errors(rec, policy):
    """段階64 第5部: 取得の作法。検索の要約だけの事実・範囲の外・紹介サイトだけの強い事実・曜日の合わない行事の日付を記録しない。"""
    r = policy["record"]
    errs = []
    basis = rec.get("basis")
    if basis is not None and basis not in (r.get("basis_values") or []):
        errs.append(f"basis は {r.get('basis_values')} のどれか")
    if basis in (r.get("basis_rejected") or []):
        errs.append("検索結果の要約は記録しない(ページの本文を読んで、書かれた事実だけを記録する)")
    need = r.get("basis_required_with") or []
    if need and all(rec.get(k) for k in need) and basis != "page":
        errs.append("種と例年の時期の記録は、ページの本文を読んだ印(basis: page)が要る")
    if rec.get("source_class") != "official":
        words = r.get("strong_fact_words") or []
        for k in r.get("strong_fact_fields") or []:
            v = rec.get(k)
            if isinstance(v, str) and any(w in v for w in words):
                errs.append(f"{k}: 災害・閉鎖・規制・休園・料金などの強い事実は、公式ページで確かめたものだけ記録する")
                break
    rc = r.get("range_check") or {}
    if rc and rec.get("prefecture") and rec["prefecture"] not in (rc.get("prefectures") or []):
        km = None
        from . import origins
        p = origins.municipal_point(rec.get("city"))
        if p:
            cat_pol = catalog_mod.load_policy()
            km = catalog_mod.range_from(cat_pol, p, cat_pol["range_limit"]["default_origin"])["km"]
        if km is None or km > catalog_mod.load_policy()["range_limit"]["max_km"]:
            errs.append(f"{rec['prefecture']}{rec.get('city') or ''}は範囲(出発地から250km前後)の外か、範囲を確かめられない。記録しない")
    ev = rec.get("event")
    if isinstance(ev, dict):
        wd = ev.get("weekdays")                                     # 原文の曜日(「10月29日(木)〜11月19日(木)」→ [木, 木])。年が正しいかの確かめ
        names = "月火水木金土日"
        for k, w in zip(("start", "end"), wd or []):
            try:
                d = date.fromisoformat(ev.get(k) or "")
            except (TypeError, ValueError):
                continue
            if w and names[d.weekday()] != w:
                errs.append(f"event.{k} の曜日が原文({w})と合わない(年が違う可能性。記録しない)")
    return errs


FIELDS = ("subject", "spot", "name", "city", "prefecture", "area", "kind", "state", "state_date", "state_date_text", "typical", "event", "url", "publisher",
          "source_class", "species", "practical", "provisional_search", "source_id", "notice", "basis",
          "source_year",                         # 段階72 第6部 1: 出典のページの年(古い年の投稿の「例年」を年つきで出す)
          "research",                            # 段階78 第4部: その場で調べた印 {at, brief, question}
          "closed_period", "best_conditions",    # 段階82 第3部 1
          "part", "unseen",                      # 指示書 current-status 第 2・3 部(下の注)
          "embedded_post",                       # 指示書 open-question-breadth の続き 第3部: 公式ページに載った発行元自身の投稿の印・投稿の日付・読んだときの投稿の文の写し
          "listed_months", "excluded_kind_confirmed")   # 月別の花の一覧に名前が載る月・カタログで外した花の確かめ
# 指示書 current-status 第 2・3 部: どのあたりか・見ていない所(利用者の記録): 行けない時期(冬期閉鎖など)・特によいとされる条件(公式に書かれているときだけ)


STATE_DATE_RES = (re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})\s*(?:現在|時点)"), re.compile(r"(\d{1,2})月(\d{1,2})日\s*(?:現在|時点)"))


DAY_ONLY_RE = re.compile(r"(?<![\d/月])(\d{1,2})日\s*(?:現在|時点)")        # 段階37: 「01日現在」のように月がない書き方


def _day_only(day, ra):
    """月のない「D日」→ 読んだ日以前でいちばん近いその日(11/1 に読んだ「01日」→ 11/1、「31日」→ 10/31)。"""
    y, m = ra.year, ra.month
    for _ in range(13):
        if day <= calendar.monthrange(y, m)[1]:
            d = date(y, m, day)
            if d <= ra:
                return d
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return None


def state_date_from_text(text, read_at, with_kind=False):
    """状態の原文に書かれた「10/25現在」「10月8日現在」→ YYYY-MM-DD(年は読んだ日から。読んだ日より後なら前の年)。
    段階37: 月のない「01日現在」は、読んだ日以前でいちばん近いその日(種類 day_only)。なければ None。
    with_kind=True なら (日付, 種類 "month_day" / "day_only")。"""
    t = unicodedata.normalize("NFKC", text or "")
    ra = date.fromisoformat(str(read_at)[:10])
    out = (None, None)
    for rx in STATE_DATE_RES:
        m = rx.search(t)
        if m:
            try:
                d = date(ra.year, int(m.group(1)), int(m.group(2)))
            except ValueError:
                d = None
            if d is not None and d > ra:
                d = date(ra.year - 1, d.month, d.day)
            out = (d.isoformat() if d else None, "month_day")
            break
    else:
        m = DAY_ONLY_RE.search(t)
        if m and 1 <= int(m.group(1)) <= 31:
            d = _day_only(int(m.group(1)), ra)
            out = (d.isoformat() if d else None, "day_only")
    return out if with_kind else out[0]


SENTENCE_ENDS = "。！？!?"


def clip_text(text, mx):
    """長い原文を mx 字以内に。語の途中では切らず、文の終わり(無ければ「、」「・」の前)で切って「…」を付ける(2026-12-26)。"""
    t = str(text or "")
    if len(t) <= mx:
        return t
    head = t[: mx - 1]
    i = max(head.rfind(ch) for ch in SENTENCE_ENDS)
    if i > 0:
        return head[: i + 1] + "…"
    i = max(head.rfind(ch) for ch in "、・,")
    return (head[:i] if i > 0 else head) + "…"


def mend_cut(text, policy=None):
    """前に上限の字数ちょうどで切れたまま残っている記録の原文を、文の切れ目までにして「…」を付ける(記録は書き換えない。見せるときだけ)。"""
    t = str(text or "")
    mx = _v((policy or load_policy())["record"]["max_raw_chars"])
    return clip_text(t + "…", mx) if len(t) == mx and t[-1] not in SENTENCE_ENDS + "…" else t


def make_record(rec, policy, read_at):
    """検査に通った読んだ事実 → 記録の 1 行(原文は 80 字まで。正規化した語・読んだ時刻はコードが入れる)。"""
    mx = _v(policy["record"]["max_raw_chars"])
    out = {k: rec.get(k) for k in FIELDS if rec.get(k) is not None}
    out["state"] = clip_text(rec.get("state"), mx)          # 段階69 第3部 4: 名所の登録(種と例年の時期)・行事は今の状態がなくてよい(状態不明として持つ)
    if out.get("notice"):                        # 段階58 第2部: 開園日・閉鎖・規制などのお知らせ(短くまとめた語。公式のページのときだけ答えに使う)
        out["notice"] = str(out["notice"])[:mx]
    if out.get("practical"):                     # 段階52: 読めた公式ページの実用情報(アクセス・駐車場・運行・開園時間の変更など)の短い原文
        out["practical"] = str(out["practical"])[:mx]
    if out.get("typical"):
        out["typical"] = str(out["typical"])[:mx]
    for k in ("closed_period", "best_conditions"):      # 段階82 第3部 1
        if out.get(k):
            out[k] = str(out[k])[:mx]
    out["state_norm"] = normalize(rec["subject"], out["state"], policy) if out["state"] else policy["unknown_state"]
    out.setdefault("state_date", None)
    if out.get("state_date_text"):
        out["state_date_text"] = str(out["state_date_text"])[:mx]
    if not out["state_date"]:                    # 段階37: 月のない「01日現在」(状態の原文か state_date_text)は、読んだ日以前でいちばん近いその日として補い、印を残す
        d, kind = state_date_from_text(out.get("state_date_text") or out["state"], read_at.isoformat(), with_kind=True)
        if d and (kind == "day_only" or out.get("state_date_text")):
            out["state_date"] = d
            out["state_date_inferred"] = policy["state_date_inferred"][kind]
    out["host"] = urlparse(rec["url"]).hostname if rec.get("url") else None
    out["read_at"] = read_at.isoformat()
    return out


def confirmed_path(subject, env=None, policy=None):
    """段階37: 同じ事実を読み直したときの「最後に確かめた日時」(記録の行は書き換えず、別のファイルに持つ)。"""
    policy = policy or load_policy()
    return data_path(policy["record"]["dir"], env) / f"{subject}.confirmed.json"


def read_confirmed(subject, env=None, policy=None):
    try:
        return json.loads(confirmed_path(subject, env, policy).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _theme_kinds():
    """段階82 第3部: 花ではないテーマ(苔など)の種の語。季節の花の候補には入れない(テーマの質問だけが引く)。"""
    from . import knowledge as K
    try:
        return set(K.themes_cfg().get("species_themes") or [])
    except (OSError, ValueError, KeyError):
        return set()


def read_records(subject, env=None, policy=None, include_themes=False, include_detail=False):
    p = log_path(subject, env, policy)
    if not p.exists():
        return []
    policy = policy or load_policy()
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    if not include_themes:
        tk = _theme_kinds()
        rows = [r for r in rows if r.get("kind") not in tk]
    rows = [r for r in rows if not _blocked_host(r.get("host") or urlparse(r.get("url") or "").hostname, policy)]   # 段階47
    rows = [r for r in rows if not _reprint_of_blocked(r, policy)]   # 段階52: 転載を含むウェザーニュース由来
    rows = [r for r in rows if not _gated_unusable(r, policy)]       # 段階57 第11部: 承認待ちの公式データ
    rows = [r for r in rows if not _ledger_gated(r, subject, policy)]   # 段階60 第9部: 台帳で承認待ちの公式の情報源(同じ形で統一)
    rows = [r for r in rows if not _sns_host(r.get("host") or urlparse(r.get("url") or "").hostname, policy)]    # 段階58 第4部
    rows = [r for r in rows if not _restricted_unusable(r, policy)]  # 段階54: 山と溪谷オンライン由来は、承認まで・規則を満たすものだけ
    if not include_detail:                      # 指示書 current-status 第 2・3 部: 名所の一部の記録(part)・利用者の記録は、順位・候補の現況に使わない
        rows = [r for r in rows if not r.get("part") and r.get("source_class") != "user"]
    conf = read_confirmed(subject, env, policy)
    for r in rows:                              # 正規化は読むたびに今の方針でやり直す(語の表を直したら古い記録にも効く。原文は残っている)
        r["state_norm"] = normalize_with_legend(r.get("subject") or subject, r.get("state"), r.get("publisher"), policy)
        if not r.get("state_date"):             # 段階35: 状態の日付が欄になくても、原文の「10/25現在」を状態の日付として使う(記録のファイルは書き換えない)
            r["state_date_from_text"] = state_date_from_text(r.get("state"), r["read_at"])
        c = conf.get(dup_key_text(r))
        if c and c.get("last_confirmed_at", "") > r["read_at"]:
            r["last_confirmed_at"] = c["last_confirmed_at"]
    return rows


def _dup_key(r):
    """段階37: 同じ名所・同じ状態の語・同じ状態の日付(と同じ例年の時期・行事)の記録は、URL や読んだ日が違っても新しい記録に数えない。"""
    ev = r.get("event")
    return [r.get("spot") or _key(r.get("name")), unicodedata.normalize("NFKC", r.get("state") or "").strip(), state_date_of(r),
            r.get("typical"), json.dumps(ev, ensure_ascii=False, sort_keys=True) if ev else None, r.get("area"), r.get("prefecture")]         + ([r["practical"]] if r.get("practical") else [])          + (["part", r.get("part"), r.get("source_class")] if r.get("part") or r.get("source_class") == "user" else [])         + (["listed_months", r.get("kind"), r.get("listed_months")] if r.get("listed_months") else []) \
        + (["year_end", r["notice"], r.get("url")] if str(r.get("notice") or "").startswith(("年末年始の開園", "年末年始の休園")) else [])          # 段階52: 実用情報が違えば別の記録（付いていない記録の鍵は従来どおり）


def dup_key_text(r):
    return json.dumps(_dup_key(r), ensure_ascii=False)


def record(batch, *, env=None, policy=None, now=None):
    """読んだ事実の配列を記録に追記する。→ {written, duplicates, rejected: [{index, errors}]}。ホストでは拒否しない。"""
    policy = policy or load_policy()
    read_at = now or clock_now()
    written, dup, rejected = [], 0, []
    by_subject = {}
    by_url = {}                                  # 段階35: ページごとの新しい記録・重複の数(窓口の「読み直しました」の根拠)
    for i, rec in enumerate(batch):
        errs = validate(rec, policy) if isinstance(rec, dict) else ["記録は JSON のオブジェクト"]
        if errs:
            rejected.append({"index": i, "errors": errs})
            continue
        by_subject.setdefault(rec["subject"], []).append(make_record(rec, policy, read_at))
    for subject, rows in by_subject.items():
        have = {dup_key_text(r) for r in read_records(subject, env, policy, include_detail=True)}
        conf = read_confirmed(subject, env, policy)
        conf_changed = False
        p = log_path(subject, env, policy)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8", newline="") as f:
            for r in rows:
                if not r.get("state_date"):        # 重複の判定は、読むときと同じく原文の「10/25現在」も状態の日付として扱う(記録の行には入れない)
                    k = dup_key_text({**r, "state_date_from_text": state_date_from_text(r.get("state"), r["read_at"])})
                else:
                    k = dup_key_text(r)
                u = by_url.setdefault(r.get("url"), {"url": r.get("url"), "publisher": r.get("publisher"), "source_class": r["source_class"],
                                                  "written": 0, "duplicates": 0})
                if k in have:
                    dup += 1
                    u["duplicates"] += 1
                    conf.setdefault(k, {}).update(last_confirmed_at=r["read_at"], url=r.get("url"))   # 段階37: 新しい記録にせず、最後に確かめた日時だけ更新する
                    conf_changed = True
                    continue
                have.add(k)
                u["written"] += 1
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                written.append(r)
        if conf_changed:
            confirmed_path(subject, env, policy).write_text(json.dumps(conf, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"written": len(written), "duplicates": dup, "rejected": rejected, "by_url": list(by_url.values()), "records": written}


# ---- 候補(名所の一覧 + 既存の名所カタログ) ----

def event_derived(w, events, policy=None, name=None):
    """例年の時期として置かれた期間が、行事の期間を写したものか(段階35)。
    同じ月日の行事がある、または注記に「行事の期間」を表す語(policy の typical.event_note_words)がある → True。
    段階64 第2部 3: 名所の名前が行事・展示の名前(typical.event_name_words。「平塚八幡宮 菊花展」)なら、その名所の期間も行事の期間。"""
    words = ((policy or {}).get("typical") or {}).get("event_note_words") or ["期間", "フェスタ", "フェスティバル", "まつり", "祭", "開放"]
    name_words = ((policy or {}).get("typical") or {}).get("event_name_words") or []
    if name and any(x in name for x in name_words):
        return True
    for ev in events or []:
        if ev.get("start") and ev.get("end") and str(ev["start"])[5:] == w.get("start") and str(ev["end"])[5:] == w.get("end"):
            return True
    return any(x in (w.get("note") or "") for x in words)


_NOTE_DAY_RE = re.compile(r"\d{1,2}\s*月\s*\d{1,2}\s*日|\d{1,2}/\d{1,2}")


def _window_md(tw):
    return f"{int(tw['start'][:2])}/{int(tw['start'][3:])}〜{int(tw['end'][:2])}/{int(tw['end'][3:])}"


def window_plain_text(tw):
    """段階81 第1部 1: 名所カタログの例年の窓の、ガイドの資料に出す文(typical の text_thirds。今までの形の text は月日のまま)。
    窓の端が旬の区切り(始まり 1・11・21 日、終わり 10・20 日・月末)にそろい、備考(原文)に日付(「12月21日」「12/21」)がなければ、
    旬で書く(「12月下旬〜2月下旬」)。記録が旬なのに答えで日付(「12月21日から」)にならないように。それ以外は月日(「12/21〜2/28」)。"""
    s, e = str(tw["start"]), str(tw["end"])
    md = f"{int(s[:2])}/{int(s[3:])}〜{int(e[:2])}/{int(e[3:])}"
    try:
        sm, sd, em, ed = int(s[:2]), int(s[3:]), int(e[:2]), int(e[3:])
    except ValueError:
        return md
    if _NOTE_DAY_RE.search(str(tw.get("note") or "")):
        return md
    from . import season_place as SP
    if is_year_round({"start": s, "end": e}):
        return SP.window_text(s, e, SP.cfg()["text"]["thirds"])
    thirds = SP.cfg()["text"]["thirds"]
    starts = {int(a) for a, _ in thirds.values()}
    ends = {int(b) for _, b in thirds.values() if int(b) < 28}
    month_ends = {calendar.monthrange(y, em)[1] for y in (2023, 2024)}          # 平年・うるう年の月末(2 月は 28・29)
    if sd in starts and (ed in ends or ed in month_ends):
        return _third_text(s, e)
    return md


def window_note_text(tw, policy=None):
    """段階67 第3部 5: 名所カタログの例年の窓の文。備考(note)は最初の文だけ使い、作業のメモ(「記載がない」「確認」「承認」など)なら使わず月日の文にする。
    """
    md = f"{int(tw['start'][:2])}/{int(tw['start'][3:])}〜{int(tw['end'][:2])}/{int(tw['end'][3:])}"
    note = re.split(r"[。\n]", str(tw.get("note") or ""), maxsplit=1)[0].strip()
    memo = ((policy or load_policy()).get("typical") or {}).get("note_memo_re")
    paren_memo = ((policy or load_policy()).get("typical") or {}).get("note_paren_memo_re")
    if paren_memo:                                         # 括弧の中の作業のメモ(「(初旬は上旬として 01 にした)」)は外す
        note = re.sub(r"[(（][^()（）]*(" + paren_memo + r")[^()（）]*[)）]", "", note).strip()
    if not note or (memo and re.search(memo, note)):
        return md
    return note


def _pub_name(url, e):
    """段階67 第1部 4: 発行元は名前(「二宮町」)。ドメインを答えに出さない。分からなければ None。"""
    from . import publisher as P
    title = next((s.get("title") for s in e.get("sources") or [] if s.get("url") == url), None)
    return P.name(url, e, title)


def _pub_official(url):
    """段階67 第1部 3(承認欄 C): 町・市・県・国の自身のページは、通信先の承認とは別に「公式」と表示する。"""
    from . import publisher as P
    return P.shows_official(url)                                     # 段階69 第6部: 当事者のサイトも「公式」と表示


def festival_on_dates(f, dates):
    """段階67 第3部 2: 対象の日と関係のない行事(対象の日より前に終わる・対象の日にない 1 日だけの行事)は出さない。日付が読めなければ残す。"""
    if not dates:
        return True
    try:
        s, e = date.fromisoformat(str(f["start"])[:10]), date.fromisoformat(str(f["end"])[:10])
    except (KeyError, TypeError, ValueError):
        return True
    ds = [d if isinstance(d, date) else date.fromisoformat(str(d)[:10]) for d in dates]
    if e < min(ds):
        return False
    if s == e and s not in ds:
        return False
    return True


def _typical_from_catalog(e, policy=None):
    out = []
    tw = e.get("typical_window")
    if tw:
        out.append({"text": window_note_text(tw, policy), "text_thirds": window_note_text(tw, policy) if tw.get("note") and window_note_text(tw, policy) != _window_md(tw) else window_plain_text(tw),
                    "start": tw["start"], "end": tw["end"], "url": tw.get("source_url"), "publisher": _pub_name(tw.get("source_url"), e),
                    "year": None, "source_class": "official", "publisher_official": _pub_official(tw.get("source_url"))})
    for w in e.get("flower_windows") or []:
        out.append({"text": f"{int(w['start'][:2])}/{int(w['start'][3:])}〜{int(w['end'][:2])}/{int(w['end'][3:])}", "kind": w["kind"],
                    "text_thirds": window_plain_text(w),        # 段階81 第1部 1: ガイドの資料は旬で書く(記録が旬のとき日付にしない)
                    "start": w["start"], "end": w["end"], "url": w["source_url"], "publisher": w.get("publisher") or _pub_name(w["source_url"], e),
                    "year": w.get("source_year"), "source_class": "secondary" if (w.get("source_class") == "secondary" or w.get("unapproved_host")) else "official",
                    "publisher_official": _pub_official(w["source_url"]),
                    "event_derived": event_derived(w, e.get("events"), policy, e.get("name"))})
    return out


def _events_from_catalog(e):
    return [{"name": v["name"], "kind": v.get("kind"), "start": v["start"], "end": v["end"], "url": v["source_url"],
             "publisher": _pub_name(v["source_url"], e), "publisher_official": _pub_official(v["source_url"]),
             "source_class": "secondary" if (v.get("source_class") == "secondary" or v.get("unapproved_host")) else "official"}
            for v in e.get("events") or []]


def _from_catalog(e, subject, policy=None):
    t = e.get("tags") or {}
    return {"id": e["id"], "subject": subject, "name": e["name"], "prefecture": t.get("prefecture"), "city": t.get("city"),
            "area": t.get("area"), "point": e.get("point"), "elevation_m": (e.get("point") or {}).get("elevation_m"),
            "typical": _typical_from_catalog(e, policy), "events": _events_from_catalog(e),
            "pages": [{"url": s["url"], "publisher": s.get("title") or urlparse(s["url"]).hostname, "source_class": "official"} for s in e.get("sources") or []],
            "flower_kinds": t.get("flower_kinds") or [], "tree_species": list(e.get("species") or []), "from_catalog": True,
            "spot_kind": t.get("spot_kind") or _kind_by_terrain(t.get("terrain"))}


def _kind_by_terrain(terrain):
    """段階62 第3部: 名所カタログの地形 → 地点の種類(mountain/park)。山の地形があれば登山・山岳。決められなければ None。"""
    table = catalog_mod.load_policy().get("spot_kind_by_terrain") or {}
    kinds = [table[t] for t in terrain or [] if t in table]
    return "mountain" if "mountain" in kinds else (kinds[0] if kinds else None)


def _tree_names(text):
    """名所の一覧の樹種の欄(「モミジ・イチョウ」)→ 名前の一覧(段階57 第2部)。"""
    return [x.strip() for x in re.split(r"[・、,]", text or "") if x.strip()]


def _from_spot(s, policy, catalog_by_id):
    typ = []
    for t in s.get("typical") or []:
        w = parse_typical(t["text"], policy)
        x = {**t, "start": w[0] if w else None, "end": w[1] if w else None}
        x["event_derived"] = bool(t.get("event_derived")) or (bool(w) and event_derived(x, s.get("events"), {"typical": {"event_note_words": []}}))
        typ.append(x)
    c = {"id": s["id"], "subject": s["subject"], "name": s["name"], "aliases": s.get("aliases") or [], "prefecture": s.get("prefecture"),
         "city": s.get("city"), "area": s.get("area"), "point": s.get("point"), "elevation_m": s.get("elevation_m"), "elevation_note": s.get("elevation_note"),
         "typical": typ, "events": list(s.get("events") or []), "pages": list(s.get("pages") or []), "search": s.get("search"),
         "hours": s.get("hours"), "closed": s.get("closed"), "birds_note": s.get("birds_note"), "flower_kinds": s.get("flower_kinds") or [],
         "season_birds": list(s.get("season_birds") or []), "bird_area": s.get("bird_area"), "spot_kind": s.get("spot_kind"),
         "tree_species": _tree_names((s.get("trees") or {}).get("species") if isinstance(s.get("trees"), dict) else None)}
    pa = park_area(s, policy)                    # 段階38: 探鳥地ごとの範囲があれば、その範囲で集計する(半径10kmの区域をやめる)
    if pa:
        c["bird_area"] = pa["id"]
        c["bird_range"] = {k: pa[k] for k in ("radius_km", "location_precision")}
        c["bird_area_fallback"] = s.get("bird_area")
    ref = catalog_by_id.get(s.get("catalog_ref"))
    if ref:
        cat = _from_catalog(ref, s["subject"], policy)
        c["catalog_ref"] = ref["id"]
        c["catalog_name"] = ref["name"]
        c["aliases"] = c["aliases"] + [ref["name"]]
        c["point"] = cat["point"]
        c["elevation_m"] = c["elevation_m"] if c["elevation_m"] is not None else cat["elevation_m"]
        seen = {(t.get("start"), t.get("end"), t.get("kind")) for t in c["typical"]}
        c["typical"] += [t for t in cat["typical"] if (t["start"], t["end"], t.get("kind")) not in seen]
        names = {ev["name"] for ev in c["events"]}
        c["events"] += [ev for ev in cat["events"] if ev["name"] not in names]
        urls = {p["url"] for p in c["pages"]}
        c["pages"] += [p for p in cat["pages"] if p["url"] not in urls]
        c["flower_kinds"] = list(dict.fromkeys([*c["flower_kinds"], *cat["flower_kinds"]]))   # 名所の一覧とカタログの花の種類を合わせる(2026-11-28)
        c["tree_species"] = c["tree_species"] or cat.get("tree_species") or []
        c["spot_kind"] = c.get("spot_kind") or cat.get("spot_kind")
    return c


def all_candidates(subject, policy=None, spots_doc=None, catalogs=None):
    """対象の候補(名所の一覧 + 既存の名所カタログ。カタログの退役・却下の名所は除く)。"""
    policy = policy or load_policy()
    spots_doc = spots_doc if spots_doc is not None else load_spots()
    if catalogs is None:
        catalogs = {}
        cs = CATALOG_SUBJECTS.get(subject)
        if cs:
            catalogs[cs] = catalog_mod.load_catalog(cs)
    cat_entries = [e for doc in catalogs.values() for e in (doc.get("entries") or [])
                   if not e.get("example") and e.get("status") not in ("retired", "rejected")]
    by_id = {e["id"]: e for e in cat_entries}
    out = [_from_spot(s, policy, by_id) for s in spots_doc.get("spots") or [] if s["subject"] == subject]
    used = {c.get("catalog_ref") for c in out}
    out += [_from_catalog(e, subject, policy) for e in cat_entries if e["id"] not in used]
    return merge_candidates(out, policy)


def match_record(rec, cands, policy=None, alias_keys=None):
    """記録 → 候補。名所の id → 名前・別名の一致 → 別名辞書 → 名寄せ(段階60 第1部。当たりが 1 つのときだけ)。"""
    if rec.get("spot"):
        for c in cands:
            if rec["spot"] in (c["id"], c.get("catalog_ref")):
                return c
    k = _key(rec.get("name"))
    if not k:
        return None
    for c in cands:
        if k in _name_keys(c):
            return c
    alias_keys = place_alias_keys() if alias_keys is None else alias_keys
    off = alias_keys.get(k)
    if off:
        hits = [c for c in cands if off in _name_keys(c)]
        if len(hits) == 1:
            return hits[0]
    cfg = merge_cfg(policy)
    hits = [c for c in cands if _city_ok(rec.get("city"), c.get("city"))
            and any(name_contained(rec.get("name"), n, cfg) for n in (c["name"], c.get("catalog_name")) if n)]
    return hits[0] if len(hits) == 1 else None


def _name_keys(c):
    return [_key(n) for n in [c["name"], *(c.get("aliases") or [])]]


def assign_records(recs, cands, policy=None, env=None):
    """記録を候補に 1 回ずつ割り当てる(候補 id → 記録の一覧、どの候補にも当たらない記録の一覧)。"""
    alias_keys = place_alias_keys(env)
    by_c = {c["id"]: [] for c in cands}
    rest = []
    for r in recs:
        c = match_record(r, cands, policy, alias_keys)
        (by_c[c["id"]] if c else rest).append(r)
    return by_c, rest


# ---- 名寄せ(段階60 第1部。値は方針の merge) ----

PLACE_ALIAS_PATH = DATA_FILES_DIR / "ask" / "place_aliases.yaml"
PLACE_ALIAS_LOCAL = "ask/place_aliases.json"


def place_alias_table(env=None):
    """別名辞書(リポジトリの辞書 + 手元で確かめて足した分)。別名 → 正式名称。"""
    table = dict((yamlcache.load(PLACE_ALIAS_PATH) or {}).get("aliases") or {})
    try:
        table.update(json.loads(Path(data_path(PLACE_ALIAS_LOCAL, env)).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return table


def place_alias_keys(env=None):
    return {_key(a): _key(o) for a, o in place_alias_table(env).items() if _key(a) and _key(o)}


def merge_cfg(policy=None):
    m = (policy or load_policy()).get("merge") or {}
    return {"max_km": _v(m.get("max_km")), "min": _v(m.get("min_key_chars")), "seps": list(m.get("list_separators") or [])}


def _city_ok(a, b):
    """市区町村が食い違わない(どちらかが空・同じ・一方が他方を含む「立川市・昭島市」)。"""
    return not a or not b or a in b or b in a


def name_contained(short, long_, cfg):
    """短い名前(照合用の形)が長い名前に含まれる(「仙石原(長安寺)」→「箱根 仙石原(長安寺)」)。
    長い名前が複数の地点を並べたもの(「中禅寺湖・華厳滝」)のときは含めない(一部の地点だけの名前と取り違えない)。"""
    ks, kl = _key(short), _key(long_)
    if not ks or not kl or ks == kl or len(ks) < cfg["min"] or len(ks) > len(kl) or ks not in kl:
        return False
    seps = cfg["seps"]
    if seps:
        parts = [p for p in re.split("|".join(re.escape(x) for x in seps), unicodedata.normalize("NFKC", long_ or "")) if _key(p)]
        if len(parts) >= 2:
            return False
    return True


def same_place(a, b, cfg):
    """2 つの名前が同じ名所の表記ゆれか(どちら向きでも)。"""
    return _key(a) == _key(b) or name_contained(a, b, cfg) or name_contained(b, a, cfg)


def _point(c):
    p = c.get("point")
    if isinstance(p, dict) and p.get("lat") is not None and p.get("lon") is not None:
        return p["lat"], p["lon"]
    return None


def _km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def merge_candidates(cands, policy=None, env=None):
    """同じ名所が 2 つの候補になっているもの(別名辞書で同じ正式名称、または座標が近く名前が似ている)を 1 つにする。
    先の候補を残し、後の候補の名前と別名を別名に回す(データは消さない。merged に後の候補の id を残す)。"""
    cfg = merge_cfg(policy)
    alias_keys = place_alias_keys(env)
    off = lambda n: alias_keys.get(_key(n), _key(n))
    out = []
    for c in cands:
        host = None
        for k in out:
            if k["subject"] != c["subject"]:
                continue
            pk, pc = _point(k), _point(c)
            near = bool(pk and pc and _km(pk, pc) <= cfg["max_km"])
            if off(k["name"]) == off(c["name"]) or (near and _city_ok(k.get("city"), c.get("city")) and same_place(k["name"], c["name"], cfg)):
                host = k
                break
        if host is None:
            out.append(c)
            continue
        host["aliases"] = list(dict.fromkeys([*(host.get("aliases") or []), c["name"], *(c.get("aliases") or [])]))
        host.setdefault("merged", []).append(c["id"])
        for key in ("pages", "events", "typical"):
            have = list(host.get(key) or [])
            host[key] = have + [x for x in c.get(key) or [] if x not in have]
    return out


def merge_extras(rows, cfg):
    """どの候補にも当たらない記録を、名前の表記ゆれをまとめて名所ごとにする(「宮ノ下」と「箱根 宮ノ下」)。"""
    groups = []
    for r in rows:
        g = next((g for g in groups if _city_ok(r.get("city"), g["city"]) and any(same_place(r.get("name"), n, cfg) for n in g["names"])), None)
        if g is None:
            groups.append({"name": r.get("name"), "names": [r.get("name")], "city": r.get("city"), "rows": [r]})
            continue
        g["rows"].append(r)
        if r.get("name") not in g["names"]:
            g["names"].append(r.get("name"))
        g["city"] = g["city"] or r.get("city")
    return groups


# ---- 新しさ ----

def state_date_of(rec):
    """状態の日付(欄の値。なければ原文に書かれた日付)。どちらもなければ None。"""
    return rec.get("state_date") or rec.get("state_date_from_text")


def basis_date(rec):
    """新しさの基準の日(段階35): 状態の日付。状態の日付がない記録だけ、読んだ日。"""
    sd = state_date_of(rec)
    if sd:
        return date.fromisoformat(sd)
    return date.fromisoformat(max(rec["read_at"], rec.get("last_confirmed_at") or "")[:10])   # 段階37: 読み直して同じ事実なら、最後に確かめた日


def recent_enough(rec, first, policy):
    """今の状態にしてよい記録か: 新しさの基準の日が、対象の日のはじめの日より freshness.current_max_years 年以上前(ちょうど同じ月日を含む)でない。
    利用者の決定 2026-11-30(返事 6 ア)。2/29 は 2/28 に読み替える。"""
    years = _v((policy.get("freshness") or {}).get("current_max_years"))
    if not years:
        return True
    try:
        limit = first.replace(year=first.year - years)
    except ValueError:
        limit = first.replace(year=first.year - years, day=28)
    return basis_date(rec) > limit


def freshness(rec, today, subject, policy):
    if rec is None:
        return {"class": "none", "label": policy["freshness"]["labels"]["none"], "age_days": None}
    f = policy["freshness"]
    age = (today - basis_date(rec)).days
    cls = "fresh" if age <= f["fresh_days"][subject] else "stale" if age <= f["stale_days"] else "very_stale"
    return {"class": cls, "label": f["labels"][cls], "age_days": age, "basis": "state_date" if state_date_of(rec) else "read_at",
            "basis_date": basis_date(rec).isoformat()}


def best_record(rows):
    """同じ名所の記録から 1 つ(状態を持つ記録だけ → 状態の日付が新しい → 公式 → 読んだ時刻が新しい)。古い記録も捨てない(history に残る)。"""
    if not rows:
        return None
    unknown = load_policy()["unknown_state"]
    with_state = [r for r in rows if r.get("state_norm") != unknown]       # 段階47: 状態を持つ記録を使う。「状態の記載なし」の記録が新しくても、状態を持つ記録を隠さない
    rows = with_state or [r for r in rows if r.get("state") and r.get("state_date")] or rows        # 2026-12-26: 休園のお知らせだけの記録(状態の文が無い)で、様子を書いた日付つきの記録を隠さない
    return sorted(rows, key=lambda r: (basis_date(r), r.get("source_class") == "official", r["read_at"]), reverse=True)[0]


# ---- 地域 ----

def resolve(region_query, origin, policy, regions_doc=None):
    """地域の呼び名 → {name, prefectures, areas}。指定がなければ出発地の都道府県。"""
    regions_doc = regions_doc or S.load_regions()
    if region_query in (policy.get("all_range_words") or []):       # 地域の指定がない質問: 登録済みの全範囲（出発地から片道の範囲内）
        home = policy["origin_home"].get(origin)
        if home is None and origin:                              # 段階57 第8部
            from . import origins
            home = (origins.lookup(origin) or {}).get("prefecture")
        return {"name": policy["all_range_name"], "prefectures": [], "areas": [], "resolved": True, "all_range": True,
                "unknown_distance_prefectures": [home] if home else []}
    if region_query:
        r = S.resolve_region(region_query, regions_doc)
        if r is None:
            multi = resolve_multi(region_query, policy, regions_doc)
            if multi:
                return multi
            return {"name": region_query, "prefectures": [], "areas": [], "resolved": False}
        m = r.get("match") or {}
        return {"name": r["name"], "prefectures": m.get("prefectures") or [], "areas": m.get("areas") or [], "resolved": True}
    pref = policy["origin_home"].get(origin)
    return {"name": pref, "prefectures": [pref] if pref else [], "areas": [], "resolved": bool(pref), "from_origin": True}


def resolve_multi(region_query, policy, regions_doc=None):
    """段階62 第2部: 「東京か神奈川」「神奈川・埼玉」→ 都県の OR の地域 {name, prefectures, areas, parts}。どれかの部分が地域の呼び名に
    一致しなければ None(推測しない)。部分が 1 つだけのときも None。"""
    cfg = policy.get("multi_region") or {}
    if not cfg:
        return None
    regions_doc = regions_doc or S.load_regions()
    q = re.sub(cfg["strip_suffix_re"], "", (region_query or "").strip())
    names = [re.sub(cfg["strip_suffix_re"], "", x.strip()) for x in re.split(cfg["split_re"], q)]
    names = [x for x in names if x]
    if len(names) < 2:
        return None
    parts = []
    for n in names:
        r = S.resolve_region(n, regions_doc)
        if r is None:
            return None
        m = r.get("match") or {}
        if r["name"] not in {p["name"] for p in parts}:
            parts.append({"name": r["name"], "query": n, "prefectures": m.get("prefectures") or [], "areas": m.get("areas") or []})
    prefs = [x for p in parts for x in p["prefectures"]]
    areas = [x for p in parts for x in p["areas"]]
    return {"name": cfg["name_sep"].join(p["query"] for p in parts), "prefectures": list(dict.fromkeys(prefs)), "areas": list(dict.fromkeys(areas)),
            "resolved": True, "parts": parts}


def known_prefectures(regions_doc=None):
    """地域の一覧に出てくる都道府県の名前(記録の市区町村・発行元から都県を読むため)。"""
    regions_doc = regions_doc or S.load_regions()
    out = []
    for r in regions_doc.get("regions") or []:
        for p in (r.get("match") or {}).get("prefectures") or []:
            if p not in out:
                out.append(p)
    return out


def prefecture_from_text(*texts, known=None):
    """段階62 第2部: 記録の市区町村(「神奈川県」「神奈川県山北町」)や発行元(「神奈川県」)が都県の名前で始まれば、その都県。なければ None。"""
    known = known if known is not None else known_prefectures()
    for t in texts:
        t = (t or "").strip()
        for p in known:
            if t.startswith(p):
                return p
    return None


def prefecture_of_city(*cities):
    """段階73 第3部: 市区町村の名前 → 代表点の表(guide/places.yaml)か出発地の辞書の都県。「相模原市緑区」は市で引く。なければ None。"""
    from . import origins
    pl = origins.places()
    for c in cities:
        c = (c or "").strip()
        if not c:
            continue
        r = pl.get(c)
        if not r:
            m = re.match(r"^(.+?市)", c)
            r = pl.get(m.group(1)) if m else None
        if not r:
            r = origins.lookup(c)                              # 出発地の辞書(「飯能市」は飯能の別名)
        if r and r.get("prefecture"):
            return r["prefecture"]
    return None


def in_region(c, region, km=None, max_km=None):
    """地域の中か。全範囲（all_range）は、出発地からの直線距離が範囲の上限以内。距離（座標）が分からない名所は、出発地の県のものだけ入れる
    （他県の距離不明の名所は、範囲を確かめられないので入れない）。"""
    if region.get("all_range"):
        if km is None:
            return c.get("prefecture") in (region.get("unknown_distance_prefectures") or [])
        return max_km is not None and km <= max_km
    return c.get("prefecture") in region["prefectures"] or (c.get("area") in region["areas"])


# ---- refresh --plan ----

def plan(subject, *, region=None, dates, now, origin=None, env=None, policy=None, spots_doc=None, catalogs=None):
    """取りに行く対象。先頭に地域のまとめページ、続いて記録が無い・古い・かなり古い名所(新しいものは出ない)。"""
    policy = policy or load_policy()
    cat_pol = catalog_mod.load_policy()
    origin = origin or cat_pol["range_limit"]["default_origin"]
    reg = resolve(region, origin, policy)
    max_km = cat_pol["range_limit"]["max_km"]
    every = all_candidates(subject, policy, spots_doc, catalogs)
    cands = [c for c in every if in_region(c, reg, _distance(c, origin, cat_pol), max_km)]
    by_c, _ = assign_records(read_records(subject, env, policy), every, policy, env)
    today = now.date()
    items, fresh = [], []
    for c in cands:
        rows = by_c[c["id"]]
        b = best_record(rows)
        fr = freshness(b, today, subject, policy)
        if fr["class"] == "fresh":
            fresh.append(c["name"])
            continue
        items.append({"id": c["id"], "name": c["name"], "city": c.get("city"), "freshness": fr,
                      "last_state_date": b.get("state_date") if b else None,
                      "pages": [p for p in c.get("pages") or []],
                      "search": c.get("search") or policy["search_templates"][subject].format(name=c["name"], kind="・".join(c.get("flower_kinds") or []) or "")})
    prefs = sorted({c.get("prefecture") for c in cands if c.get("prefecture")} | set(reg["prefectures"]))
    summary = [] if not items else [p for pref in prefs for p in (policy["summary_pages"].get(subject) or {}).get(pref) or []]
    order = {"none": 0, "very_stale": 1, "stale": 2}
    items.sort(key=lambda x: (order[x["freshness"]["class"]], x["id"]))
    out = {"schema": "ikimono-observations-plan/1", "subject": subject, "region": reg["name"], "dates": [d.isoformat() for d in dates],
           "now": now.isoformat(), "needs_fetch": bool(items), "summary_pages": summary, "items": items, "fresh": fresh,
           "limits": policy["fetch_limits"]}
    if subject == "birds":                          # 段階36(決定2): iNaturalist の集計が古い・対象の日が期間外の区域(取り直しは inat-refresh)
        out["inat_refresh"] = inat_refresh_plan(cands, dates[0], now, origin=origin, env=env, policy=policy, cat_pol=cat_pol)
    return out


# ---- facts ----

def _covers(t, d, pad=0):
    if not t.get("start") or not t.get("end"):
        return None
    s, e = window_dates(t["start"], t["end"], d)
    return s - timedelta(days=pad) <= d <= e + timedelta(days=pad)


def _relation(cur, typ, d, policy):
    lab = policy["relation_labels"]
    if cur and cur["state_norm"] == "見頃過ぎ":
        return "after_peak"
    if typ and typ.get("start"):
        s, e = window_dates(typ["start"], typ["end"], d)
        if d < s:
            return "before_peak"
        if d > e:
            return "after_peak"
        return "in_peak"
    if cur and cur["state_norm"] == "見頃":
        return "in_peak"
    return "unknown" if "unknown" in lab else None


def _event_hits(c, dates):
    out = []
    for ev in c.get("events") or []:
        if not ev.get("start") or not ev.get("end"):
            continue
        s, e = date.fromisoformat(ev["start"]), date.fromisoformat(ev["end"])
        if any(s <= d <= e for d in dates):
            out.append(ev)
    return out


def _distance(c, origin, cat_pol, wide=False):
    """wide: 段階74(本人の指示 2026-11-10)。「遠くても」の質問では、横浜・東京からでも座標のない名所を市区町村の代表点で測る(範囲の中か確かめられる)。"""
    p = c.get("point")
    if not p or p.get("lat") is None:
        if origin in catalog_mod.origin_names(cat_pol) and not wide:         # 横浜・東京はこれまでどおり(座標のない名所は距離なし)
            return None
        from . import origins                                   # 段階57 第8部: 新しい出発地は、市区町村の代表点で測る
        p = origins.municipal_point(c.get("city"))
        if not p:
            return None
    return catalog_mod.range_from(cat_pol, p, origin)["km"]


def _publishers(c, rows):
    pubs = {(p.get("publisher") or urlparse(p.get("url") or "").hostname) for p in (c.get("typical") or []) + (c.get("pages") or [])}
    pubs |= {r.get("publisher") or r.get("host") for r in rows}
    return sorted(x for x in pubs if x)


def _md(iso):
    d = date.fromisoformat(str(iso)[:10])
    return f"{d.month}/{d.day}"


# ---- 野鳥: この時期に見られる鳥(段階35) ----

def regional_seasonality(prefecture, d, now, env=None, profile=None, cfg=None):
    """段階38: 地域全体の季節らしさ(キャッシュにあるものだけ。通信しない)。→ {name, fetched_at, by_sci: {学名: {lift, count, seasonal}}} か None。"""
    from . import profiles as P
    from .config import load_config
    from .fetch import inaturalist
    from .fetch.cache import Cache
    from .methods import observation_frequency as obsfreq
    rid = region_area_id(prefecture)
    if not rid:
        return None
    profile = profile or P.load_profiles()["birds"]
    cfg = cfg or load_config()
    area = _rounded(_area_by_id(rid), profile)
    cache = Cache(data_path(cfg["cache"]["dir"], env))
    found = _inat_aggregation(area, d, now, cache=cache, profile=profile, cfg=cfg, env=env)
    base = _baseline_entry(area, d, now, cache=cache, profile=profile, cfg=cfg) if found else None
    if not found or base is None:
        return None
    pb = load_policy()["park_birds"]
    win_rows = inaturalist.parse_species_counts(json.loads(found["entries"][0]["body"]))[0]
    con_rows = inaturalist.parse_species_counts(json.loads(found["entries"][1]["body"]))[0] if len(found["entries"]) > 1 else None
    yrows = inaturalist.parse_species_counts(json.loads(base["body"]))[0]
    ranked = obsfreq.seasonal_rank([win_rows], [yrows], lift_min=_v(pb["seasonality"]["lift_min"]), min_count=_v(pb["regional_min_window_count"]))
    cmin = _v(pb["contrast"]["contrast_min"])
    con = obsfreq.seasonal_rank([win_rows], [con_rows], lift_min=cmin, min_count=_v(pb["regional_min_window_count"])) if con_rows is not None else []
    cby = {s["name"]: s for s in con}
    by = {}
    for s in ranked:
        c = cby.get(s["name"]) or {}
        cl = c.get("lift")                          # None = 反対の季節に記録がない
        seasonal = s["seasonal"] and (con_rows is None or cl is None or cl >= cmin)
        by[s["name"]] = {"lift": s["lift"], "contrast_lift": cl, "count": s["count"], "seasonal": seasonal}
    return {"name": prefecture, "area": area["name"], "fetched_at": min([e["fetched_at"] for e in found["entries"]] + [base["fetched_at"]]),
            "by_sci": by}


def inat_season(area_id, d, now, env=None, sites_doc=None, profile=None, cfg=None, prefecture=None):
    """iNaturalist の過去の記録(キャッシュにあるものだけ。通信しない。古くても使い、取得時刻を添える)から、
    対象の日の前後の相対頻度の上位の種。→ {area, radius_km, years, window_weeks, total, species, fetched_at, url} か None。"""
    from . import profiles as P
    from .config import load_config
    from .engine import round_coord
    from .fetch import birds_live
    from .fetch.cache import Cache
    from .methods import observation_frequency as obsfreq
    from .paths import data_path as dp
    from .profiles import param
    if not area_id:
        return None
    area = _area_by_id(area_id, sites_doc)
    if not area or area.get("lat") is None:
        return None
    profile = profile or P.load_profiles()["birds"]
    cfg = cfg or load_config()
    prec = area.get("location_precision") or profile["care"]["location_precision"]
    area = dict(area, lat=round_coord(area["lat"], prec), lon=round_coord(area["lon"], prec))
    cache = Cache(dp(cfg["cache"]["dir"], env))
    found = _inat_aggregation(area, d, now, cache=cache, profile=profile, cfg=cfg, env=env)
    if found is None:
        return None
    from .fetch import inaturalist
    rows = [inaturalist.parse_species_counts(json.loads(e["body"]))[0] for e in found["entries"]]
    fetched = [e["fetched_at"] for e in found["entries"]]
    url = found["entries"][0]["url"]
    park = area.get("scope") == "park"
    pbp = load_policy()["park_birds"]
    res = obsfreq.relative_frequencies(rows, min_total=_v(pbp["min_total"]) if park else param(profile, "min_total_observations"),
                                       top_n=param(profile, "top_species"))
    if not res["enough"]:
        return {"area": area["name"], "enough": False, "total": res["total"], "fetched_at": min(fetched), "url": url, "center": found["center"], "target": d.isoformat()}
    years = param(profile, "history_years")
    out = {"area": area["name"], "radius_km": area["radius_km"], "years": years, "window_weeks": param(profile, "window_weeks"),
           "center": found["center"], "target": d.isoformat(), "total": res["total"], "enough": True, "fetched_at": min(fetched), "url": url, "publisher": "iNaturalist",
           "source_url": human_inat_url(url),               # 段階56: 実際に使った条件（場所の半径・期間）を人が開けるページ。作れなければ None
           "site_url": "https://www.inaturalist.org/",       # 段階35: 答えの出典に並べる、人が開くページ(問い合わせの URL は長く、API のため)
           "scope": area.get("scope") or "area",
           **({"months": birds_live.park_queries(area, date.fromisoformat(found["center"]), profile, cfg["live"]["inaturalist"]["per_page"],
                                                 _park_half_days())[2], "all_years": True} if park else {}),
           "species": [{"name": sp["common_name"] or sp["name"], "scientific_name": sp["name"], "count": sp["count"], "taxon_id": sp.get("taxon_id"),
                        "relative_frequency": round(sp["relative_frequency"], 3)} for sp in res["species"]]}
    # 段階38: 一年の記録(分母)がキャッシュにあれば、季節らしさの順の一覧を足す(通信しない)
    reg = regional_seasonality(prefecture, d, now, env=env, profile=profile, cfg=cfg) if prefecture else None
    if reg:                                       # 段階38(採点の後): 季節らしさは地域全体の記録で。公園の記録は「どの鳥か」だけ
        from .methods.observation_frequency import merge_counts
        merged, _t = merge_counts(rows)
        items = []
        for sci, m in merged.items():
            r = reg["by_sci"].get(sci) or {}
            cl = r.get("contrast_lift")
            items.append({"name": m["common_name"] or sci, "scientific_name": sci, "taxon_id": m["taxon_id"], "count": m["count"], "year_count": None,
                          "lift": round(r["lift"], 2) if r.get("lift") is not None else None, "seasonal": bool(r.get("seasonal")), "basis": "region",
                          "contrast_lift": round(cl, 2) if cl is not None else None})
        big = float("inf")
        seas = sorted([x for x in items if x["seasonal"]], key=lambda x: (-(x["contrast_lift"] if x["contrast_lift"] is not None else big), -x["lift"],
                                                                            -x["count"], x["scientific_name"]))
        rest = sorted([x for x in items if not x["seasonal"]], key=lambda x: (-x["count"], x["scientific_name"]))
        out["seasonal"] = seas + rest
        out["region"] = {"name": reg["name"], "area": reg["area"], "fetched_at": reg["fetched_at"]}
        return out
    base = _baseline_entry(area, date.fromisoformat(found["center"]), now, cache=cache, profile=profile, cfg=cfg)
    if base is not None:
        pb = load_policy()["park_birds"]["seasonality"]
        yrows = inaturalist.parse_species_counts(json.loads(base["body"]))[0]
        ranked = obsfreq.seasonal_rank(rows, [yrows], lift_min=_v(pb["lift_min"]), min_count=_v(pb["min_window_count"]))
        out["baseline_fetched_at"] = base["fetched_at"]
        out["seasonal"] = [{"name": s["common_name"] or s["name"], "scientific_name": s["name"], "taxon_id": s["taxon_id"], "count": s["count"],
                            "year_count": s["year_count"], "lift": round(s["lift"], 2) if s["lift"] is not None else None, "seasonal": s["seasonal"]}
                           for s in ranked]
    return out


def _baseline_entry(area, center, now, *, cache, profile, cfg):
    """一年の記録(分母)のキャッシュ(古くても使う)。なければ None。area は丸めた座標。"""
    from .fetch import birds_live
    q = _baseline_q(area, center, profile, cfg)
    e, _st = cache.get(q["url"], q["params"], now=now, ttl_s=0, allow_expired=True)
    return e


def _baseline_q(area, center, profile, cfg):
    from .fetch import birds_live
    if area.get("scope") == "park":
        return birds_live.park_queries(area, center, profile, cfg["live"]["inaturalist"]["per_page"], _park_half_days())[1]
    return birds_live.baseline_query(area, center, profile, cfg["live"]["inaturalist"]["per_page"])


def season_birds(c, rows, dates, policy):
    """この時期に見られる鳥の材料(出典と年つき): 名所の一覧に書き写した紹介(season_birds)と、前の年の同じ時期の観察の記録。"""
    d = dates[0]
    w = _v(policy["birds"]["season_window_days"])
    out = [dict(x, kind="page") for x in c.get("season_birds") or []]
    for r in rows:
        sd = state_date_of(r)
        if not sd:
            continue
        x = date.fromisoformat(sd)
        if x.year >= d.year:
            continue
        try:
            same = date(d.year, x.month, x.day)
        except ValueError:
            continue
        if abs((same - d).days) <= w:
            out.append({"kind": "past_record", "text": r["state"], "date": sd, "year": x.year, "url": r["url"],
                        "publisher": r.get("publisher"), "source_class": r["source_class"]})
    return out


def season_line(f, policy):
    """この時期に見られる鳥の 1 文(決定論)。材料がなければ、そう書く。"""
    lab = policy["birds"]["season_labels"]
    inat = f.get("inat")
    if inat and inat.get("enough") and inat.get("months"):          # 段階38: 公園ごとの範囲
        top = _v(policy["park_birds"]["sea_top_n"])
        months = policy["park_birds"]["months_label"].format(months="・".join(str(m) for m in inat["months"]))
        seas = [x["name"] for x in inat.get("seasonal") or [] if x["seasonal"]][:top]
        if seas:
            return lab["inat_park"].format(months=months, area=inat["area"], radius=inat["radius_km"], fetched=_md(inat["fetched_at"]), names="・".join(seas),
                                           region=(inat.get("region") or {}).get("name") or inat["area"])
        return lab["inat_park_plain"].format(months=months, area=inat["area"], radius=inat["radius_km"], fetched=_md(inat["fetched_at"]),
                                             names="・".join(sp["name"] for sp in inat["species"]))
    if inat and inat.get("enough") and inat.get("seasonal") and any(x["seasonal"] for x in inat["seasonal"]):    # 段階38: 季節らしさの順
        top = _v(policy["park_birds"]["sea_top_n"])
        names = "・".join([x["name"] for x in inat["seasonal"] if x["seasonal"]][:top])
        return lab["inat_seasonal"].format(years=inat["years"], weeks=inat["window_weeks"], radius=inat["radius_km"], area=inat["area"],
                                           names=names, fetched=_md(inat["fetched_at"]), center=_md(inat["center"]))
    if inat and inat.get("enough"):
        names = "・".join(sp["name"] for sp in inat["species"])
        key = "inat" if not inat.get("center") or inat["center"] == inat.get("target") else "inat_other_center"     # 段階36: 前回の集計の中心の日が対象の日と違うとき
        return lab[key].format(years=inat["years"], weeks=inat["window_weeks"], radius=inat["radius_km"], area=inat["area"],
                               names=names, fetched=_md(inat["fetched_at"]), center=_md(inat["center"]) if inat.get("center") else "")
    pr = [x for x in f.get("season_birds") or [] if x["kind"] == "past_record"]
    if pr:
        x = sorted(pr, key=lambda x: x["date"], reverse=True)[0]
        return lab["past_record"].format(year=x["year"], md=_md(x["date"]), publisher=x.get("publisher") or "", text=x["text"])
    pg = [x for x in f.get("season_birds") or [] if x["kind"] == "page"]
    if pg:
        x = pg[0]
        return lab["page"].format(publisher=x.get("publisher") or "", text=x["text"])
    cur = f.get("current")
    if cur and ((cur.get("display") or cur.get("state_raw") or "").strip() or cur.get("state_date")):   # 段階57 第4部: 観察の記録があるのに「見つかっていません」と書かない。2026-12-25: 行事だけの記録(原文も日付も無い)は観察の記録ではない
        when = f"{_md(cur['state_date'])}の" if cur.get("state_date") else ""
        return lab["with_current"].format(when=when, publisher=cur.get("publisher") or "")
    return lab["unknown"]


# ---- 野鳥: iNaturalist の集計の取り直し(段階36。利用者の決定 2026-11-01) ----

def _inat_policy(policy=None):
    return (policy or load_policy())["inat_refresh"]


def inat_index_path(env=None, policy=None):
    return data_path(_inat_policy(policy)["index_file"], env)


def read_inat_index(env=None, policy=None):
    """取り直した集計の索引(区域 ID → [{center, window_days, fetched_at, requests}])。無ければ {}。"""
    p = inat_index_path(env, policy)
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("areas") or {}
    except ValueError:
        return {}


def _write_inat_index(idx, env=None, policy=None):
    p = inat_index_path(env, policy)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name("." + p.name + ".tmp")
    tmp.write_text(json.dumps({"schema": "ikimono-inat-index/1", "areas": idx}, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8", newline="\n")
    tmp.replace(p)


PARK_AREA_PREFIX = "park:"
REGION_AREA_PREFIX = "region:"


def region_area_id(prefecture, policy=None):
    ra = ((policy or load_policy())["park_birds"].get("regional_areas") or {}).get(prefecture)
    return ra["id"] if ra else None
_PARK_AREAS = {}                                 # 段階38: 候補を作ったときの探鳥地ごとの範囲(id → 区域)。名所の一覧を差し替えたテストでも引けるように


def park_area(s, policy=None):
    """名所の bird_range(中心と半径)→ 区域 {id, name, lat, lon, radius_km, location_precision}。なければ None。
    座標は方針の location_precision に丸める(絶対ルール7)。半径の既定は方針の値。"""
    from .engine import round_coord
    br = s.get("bird_range") or {}
    if br.get("lat") is None or br.get("lon") is None:
        return None
    rp = ((policy or load_policy()).get("park_birds") or {}).get("range") or {}
    prec = rp.get("location_precision")
    a = {"id": PARK_AREA_PREFIX + s["id"], "name": s["name"], "lat": round_coord(float(br["lat"]), prec), "lon": round_coord(float(br["lon"]), prec),
         "radius_km": br.get("radius_km") if br.get("radius_km") is not None else _v(rp["default_radius_km"]),
         "location_precision": prec, "status": "approved", "active": False, "scope": "park"}
    _PARK_AREAS[a["id"]] = a
    return a


def _area_by_id(area_id, sites_doc=None):
    from . import profiles as P
    if area_id and area_id.startswith(REGION_AREA_PREFIX):            # 段階38: 季節らしさを決める地域全体の区域
        ra = next((a for a in (load_policy()["park_birds"].get("regional_areas") or {}).values() if a["id"] == area_id), None)
        return dict(ra, scope="park", status="approved", active=False) if ra else None
    if area_id and area_id.startswith(PARK_AREA_PREFIX):
        if area_id not in _PARK_AREAS:
            for s in load_spots().get("spots") or []:
                if s.get("subject") == "birds":
                    park_area(s)
        return _PARK_AREAS.get(area_id)
    sites_doc = sites_doc or P.load_sites()[1]
    return next((a for a in (sites_doc.get("bird_areas") or []) + load_obs_bird_areas() if a["id"] == area_id), None)


def _rounded(area, profile):
    from .engine import round_coord
    prec = area.get("location_precision") or profile["care"]["location_precision"]
    return dict(area, lat=round_coord(area["lat"], prec), lon=round_coord(area["lon"], prec))


def contrast_months(months, policy=None):
    c = (policy or load_policy())["park_birds"]["contrast"]
    return list(c["winter"]) if set(months) & set(c["summer"]) else list(c["summer"])


def _park_half_days(policy=None):
    return _v((policy or load_policy())["park_birds"]["window"]["half_days"])


def _inat_queries(area, d, profile, cfg):
    from .fetch import birds_live
    if area.get("scope") == "park":              # 段階38: 公園ごとの範囲は、対象の日の前後にかかる月の、すべての年の記録(1 リクエスト)
        win, _y, months = birds_live.park_queries(area, d, profile, cfg["live"]["inaturalist"]["per_page"], _park_half_days())
        if area["id"].startswith(REGION_AREA_PREFIX):  # 地域全体は、反対の季節の月の記録も(季節らしさの比べ)
            return [win, birds_live.contrast_query(area, profile, cfg["live"]["inaturalist"]["per_page"], contrast_months(months))]
        return [win]
    return [q for _d, _k, q in birds_live.bird_queries(area, [d], profile, cfg["live"]["inaturalist"]["per_page"])]


def _inat_aggregation(area, d, now, *, cache, profile, cfg, env=None):
    """対象の日 d に使える集計(キャッシュにあるものだけ。通信しない)。→ {center, entries} か None。
    ①対象の日そのものの問い合わせ ②索引にある集計のうち、その期間(中心の日の前後 window_weeks 週)が d を含むもの(取得の新しい順)。"""
    from .profiles import param

    def entries_for(center):
        out = []
        for q in _inat_queries(area, center, profile, cfg):
            e, _st = cache.get(q["url"], q["params"], now=now, ttl_s=0, allow_expired=True)
            if e is None:
                return None
            out.append(e)
        return out
    ex = entries_for(d)
    if ex:
        return {"center": d.isoformat(), "entries": ex}
    span = param(profile, "window_weeks") * 7
    for it in sorted(read_inat_index(env).get(area["id"]) or [], key=lambda x: x["fetched_at"], reverse=True):
        c = date.fromisoformat(it["center"])
        if abs((d - c).days) <= span:
            ex = entries_for(c)
            if ex:
                return {"center": it["center"], "entries": ex}
    for k in range(1, span + 1):                 # 段階37: 索引ができる前(段階36より前)に取った集計も、期間(前後 window_weeks 週)が d を含めば使う(近い日から)
        for c in (d - timedelta(days=k), d + timedelta(days=k)):
            ex = entries_for(c)
            if ex:
                return {"center": c.isoformat(), "entries": ex}
    return None


def inat_status(area_id, d, now, *, env=None, policy=None, sites_doc=None, profile=None, cfg=None):
    """区域の集計の状態(通信しない)。state: fresh / stale(取得が max_age_days より古い)/
    out_of_period(前回の集計の期間から対象の日が外れた)/ none(対象の日に使える集計がない)。"""
    from . import profiles as P
    from .config import load_config
    from .fetch.cache import Cache
    policy = policy or load_policy()
    area = _area_by_id(area_id, sites_doc)
    if not area or area.get("lat") is None:
        return None
    profile = profile or P.load_profiles()["birds"]
    cfg = cfg or load_config()
    area = _rounded(area, profile)
    cache = Cache(data_path(cfg["cache"]["dir"], env))
    found = _inat_aggregation(area, d, now, cache=cache, profile=profile, cfg=cfg, env=env)
    out = {"area": area_id, "name": area["name"], "requests": len(_inat_queries(area, d, profile, cfg)),
           "center": None, "fetched_at": None, "age_days": None}
    if area.get("scope") == "park":              # 段階38: 公園ごとの範囲は、一年の記録(分母)も要る(古ければ 1 リクエスト足す)
        out["baseline_needed"] = _baseline_needed(area, d, now, cache=cache, profile=profile, cfg=cfg, policy=policy)
        out["requests"] += 1 if out["baseline_needed"] else 0
    if found is None:
        out["state"] = "out_of_period" if read_inat_index(env, policy).get(area_id) else "none"
        return out
    oldest = min(datetime.fromisoformat(e["fetched_at"]) for e in found["entries"])
    age = (now - oldest).total_seconds() / 86400
    out.update(center=found["center"], fetched_at=oldest.isoformat(timespec="seconds"), age_days=round(age, 2))
    out["state"] = "stale" if age > _v(_inat_policy(policy)["max_age_days"]) else "fresh"
    if out["state"] == "fresh" and out.get("baseline_needed"):
        out["state"] = "stale"                   # 窓は新しいが、一年の記録(分母)がない・古い
        out["requests"] = 1
        out["baseline_only"] = True
    return out


def _baseline_needed(area, d, now, *, cache, profile, cfg, policy=None):
    e = _baseline_entry(area, d, now, cache=cache, profile=profile, cfg=cfg)
    if e is None:
        return True
    age = (now - datetime.fromisoformat(e["fetched_at"])).total_seconds() / 86400
    return age > _v((policy or load_policy())["park_birds"]["baseline_max_age_days"])


def inat_refresh_plan(cands, d, now, *, origin=None, env=None, policy=None, cat_pol=None):
    """候補の名所の区域のうち、取り直す区域(1 回の質問の上限の中で、取る順)。通信しない。
    順: 対象の日に使える集計がない区域 → 古い区域。同じなら出発地から近い名所の区域。上限に収まらない区域は deferred(古い集計を日付つきで使う)。"""
    policy = policy or load_policy()
    cat_pol = cat_pol or catalog_mod.load_policy()
    origin = origin or cat_pol["range_limit"]["default_origin"]
    limit = _v(_inat_policy(policy)["max_requests_per_question"])
    near, region_near = {}, {}
    for c in cands:
        a = c.get("bird_area")
        if a:
            dk = _distance(c, origin, cat_pol)
            if dk is None and a.startswith(PARK_AREA_PREFIX):     # 2026-12-15: 名所の座標が無い探鳥地(水元公園)は、出典つきの探鳥地の範囲の
                pa = _area_by_id(a) or {}                         # 中心(丸めた値)で測る。取る順だけに使う(答えの距離には使わない)
                if pa.get("lat") is not None and pa.get("lon") is not None:
                    dk = catalog_mod.range_from(cat_pol, {"lat": pa["lat"], "lon": pa["lon"]}, origin)["km"]
            dk = dk if dk is not None else float("inf")
            near[a] = min(near.get(a, float("inf")), dk)
            rid = region_area_id(c.get("prefecture"), policy) if a.startswith(PARK_AREA_PREFIX) else None
            if rid:
                region_near[rid] = min(region_near.get(rid, float("inf")), dk)
    # 段階38: 季節らしさを決める地域全体の区域は、その都県の探鳥地より先に取る。
    # 2026-12-15(本人の決定。12/15 の報告 9章 3番): 出発地の都県(方針の origin_home)の地域の区域をいちばん先に、
    # ほかの都県の地域の区域は、その都県のいちばん近い探鳥地の直前(出発地の近くの探鳥地より後)にする。
    # 東京から聞いたとき、神奈川県の地域の区域が上限 10 のうち 3 を使い、都内の探鳥地が次の回に回っていたため。
    home = region_area_id((policy.get("origin_home") or {}).get(origin), policy)
    first = set()
    for rid, dk in region_near.items():
        if rid == home:
            first.add(rid)
            near[rid] = -1.0
        else:
            near[rid] = dk                                # 同じ距離なら地域の区域が先(下の並べ方の 4 つ目)
    sts = [x for x in (inat_status(a, d, now, env=env, policy=policy) for a in sorted(near)) if x]
    rank = {"none": 0, "out_of_period": 0, "stale": 1}
    todo = sorted([x for x in sts if x["state"] != "fresh"], key=lambda x: (x["area"] not in first, rank[x["state"]], near[x["area"]],
                                                                         not x["area"].startswith(REGION_AREA_PREFIX), x["area"]))
    used, areas, deferred = 0, [], []
    for x in todo:
        if used + x["requests"] <= limit:
            used += x["requests"]
            areas.append(x)
        else:
            deferred.append(x)
    return {"needed": bool(areas), "date": d.isoformat(), "max_requests": limit, "planned_requests": used,
            "areas": areas, "deferred": deferred, "fresh": [x for x in sts if x["state"] == "fresh"]}


def inat_refresh(area_ids, d, now, *, max_requests, env=None, policy=None, http_get=None, sleep=None, clock=None, budget=None):
    """区域の集計を iNaturalist から取り直す(実通信。計測フックの下で。--max-requests 必須・1 回の質問の上限を超えない)。
    上限に収まらない区域は取らない(古い集計を日付つきで使う)。取れた集計を索引に書く。通信の失敗は記録して残りを止める。
    → {requests, max_requests, fetched, deferred, errors}"""
    import time
    from . import profiles as P
    from .config import load_config
    from .fetch import ParseError, birds_live
    from .fetch.cache import Cache
    from .fetch.live import LiveError
    from .profiles import param
    policy = policy or load_policy()
    if max_requests is None or max_requests < 1:
        raise ValueError("--max-requests (1 以上)が必要")
    max_requests = min(max_requests, _v(_inat_policy(policy)["max_requests_per_question"]))
    profile, cfg = P.load_profiles()["birds"], load_config()
    cache = Cache(data_path(cfg["cache"]["dir"], env))
    unparsed = data_path(cfg["cache"]["unparsed_dir"], env)
    sleep = sleep or time.sleep
    idx = read_inat_index(env, policy)
    out = {"requests": 0, "max_requests": max_requests, "fetched": [], "deferred": [], "errors": []}
    if budget is not None:                                             # 段階38: 単体の上限(上限・間隔・許可ホスト・記録)で包む
        http_get = budget(http_get or (lambda u: birds_live.default_http_get(u, user_agent=cfg["live"]["user_agent"], timeout=cfg["live"]["timeout_s"])))
    for aid in area_ids:
        area = _area_by_id(aid)
        if not area or area.get("lat") is None:
            out["errors"].append({"area": aid, "error": "unknown_area"})
            continue
        area = _rounded(area, profile)
        qs = _inat_queries(area, d, profile, cfg)
        need_base = area.get("scope") == "park" and _baseline_needed(area, d, now, cache=cache, profile=profile, cfg=cfg, policy=policy)
        have = all(cache.get(q["url"], q["params"], now=now, ttl_s=_v(_inat_policy(policy)["max_age_days"]) * 86400)[0] for q in qs)
        n_need = (0 if have else len(qs)) + (1 if need_base else 0)
        left = max_requests - out["requests"]
        if n_need > left:
            out["deferred"].append({"area": aid, "requests": n_need, "reason": "max_requests"})
            continue
        if out["requests"] > 0 and n_need:
            sleep(cfg["live"]["min_interval_s"])                      # 区域の間でも間隔を空ける
        try:
            if have:
                rep = {"requests": 0, "cache_hits": len(qs), "warnings": []}
            elif area.get("scope") == "park":            # 段階38: 公園ごとの範囲の問い合わせ(1 リクエスト)
                for q in qs:
                    birds_live.fetch_baseline(area, d, profile, now, cache=cache, cfg=cfg, unparsed_dir=unparsed, clock=clock, q=q,
                                              http_get=http_get or (lambda u: birds_live.default_http_get(u, user_agent=cfg["live"]["user_agent"], timeout=cfg["live"]["timeout_s"])))
                rep = {"requests": len(qs), "cache_hits": 0, "warnings": []}
            else:
                _inputs, rep = birds_live.fetch_bird_counts(area, [d], profile, now, cache=cache, cfg=cfg, http_get=http_get, live=True,
                                                            max_requests=left, unparsed_dir=unparsed, sleep=sleep, clock=clock)
            if need_base:
                if rep["requests"]:
                    sleep(cfg["live"]["min_interval_s"])
                birds_live.fetch_baseline(area, d, profile, now, cache=cache, cfg=cfg, unparsed_dir=unparsed, clock=clock, q=_baseline_q(area, d, profile, cfg),
                                          http_get=http_get or (lambda u: birds_live.default_http_get(u, user_agent=cfg["live"]["user_agent"], timeout=cfg["live"]["timeout_s"])))
                rep = {**rep, "requests": rep["requests"] + 1}
        except (LiveError, ParseError) as e:
            out["errors"].append({"area": aid, "error": str(e)})
            break                                                      # 同じ通信先の残りは止める
        out["requests"] += rep["requests"]
        got = [cache.get(q["url"], q["params"], now=now, ttl_s=0, allow_expired=True)[0] for q in qs]
        if any(e is None for e in got):
            out["errors"].append({"area": aid, "error": "incomplete", "warnings": rep["warnings"]})
            continue
        ent = {"center": d.isoformat(), "window_days": param(profile, "window_weeks") * 7,
               "fetched_at": min(e["fetched_at"] for e in got), "requests": rep["requests"]}
        idx[aid] = [x for x in idx.get(aid) or [] if x["center"] != ent["center"]] + [ent]
        out["fetched"].append({"area": aid, "requests": rep["requests"], "cache_hits": rep["cache_hits"], "fetched_at": ent["fetched_at"]})
    if out["fetched"]:
        _write_inat_index(idx, env, policy)
    return out


# ---- 野鳥: 公園ごとに見られる鳥(段階38。指示書 3-1) ----

BIRD_TAXA_PATH = DATA_FILES_DIR / "guide" / "bird_taxa.yaml"


def known_bird_names(extra=()):
    """記録の原文から鳥の名前を拾うための和名の辞書: data/guide/bird_taxa.yaml の和名 + extra(その公園の集計の和名など)。"""
    names = set(x for x in extra if x)
    if BIRD_TAXA_PATH.exists():
        for r in (yamlcache.load(BIRD_TAXA_PATH) or {}).get("taxa") or []:
            if r.get("name"):
                names.add(r["name"])
    return names


def bird_names_in(text, names, min_len=2):
    """原文に書かれた鳥の名前(辞書にあるものだけ。長い名前を先に。「アオサギ」の中の「サギ」は拾わない)。出てきた順。"""
    t = unicodedata.normalize("NFKC", text or "")
    hits = []
    for n in sorted({x for x in names if len(x) >= min_len}, key=lambda x: (-len(x), x)):
        i = t.find(n)
        while i >= 0:
            hits.append((i, n))
            t = t[:i] + "\uffff" * len(n) + t[i + len(n):]
            i = t.find(n)
    seen, out = set(), []
    for _i, n in sorted(hits):
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def park_birds(f, rows, dates, policy, taxa_names=None):
    """公園ごとの「見られる鳥」(決定論)。材料の順: ①最近の記録 ②この時期の記録(iNaturalist。季節らしさの順。一年中多い鳥は後ろ)
    ③前の年の同じ時期の記録 ④公園の紹介。→ (鳥の一覧, 範囲の注意)。鳥ごとに 和名・材料の種類・日付か集計の期間・出典・なぜ今か。"""
    pb = policy["park_birds"]
    why, kl = pb["why"], pb["kind_labels"]
    d = dates[0]
    inat = f.get("inat") or {}
    inat_names = [x["name"] for x in (inat.get("seasonal") or inat.get("species") or [])]
    names = known_bird_names(inat_names) if taxa_names is None else set(taxa_names) | set(inat_names)
    by_sci = {x["name"]: x for x in (inat.get("seasonal") or inat.get("species") or [])}
    minl = _v(pb["name_min_len"])
    recent_w = _v(pb["recent_days"])
    out, seen = [], set()

    def add(item):
        if item["name"] in seen:
            return
        seen.add(item["name"])
        x = by_sci.get(item["name"]) or {}
        item.setdefault("scientific_name", x.get("scientific_name"))
        item.setdefault("taxon_id", x.get("taxon_id"))
        if x.get("contrast_lift") is not None and item["kind"] == "season":
            item["contrast_lift"] = x["contrast_lift"]
        item["kind_label"] = kl["recent_season"] if item.get("older") else kl[item["kind"]]
        out.append(item)
    dated = []
    for r in rows:
        sd = state_date_of(r)
        if not sd:
            continue
        dated.append((sd, r))
    for sd, r in sorted(dated, key=lambda x: (x[0], x[1]["read_at"]), reverse=True):        # ① 最近の記録(新しい順)
        gap = (d - date.fromisoformat(sd)).days
        if not (0 <= gap <= recent_w):
            continue
        for n in list(r.get("species") or []) + bird_names_in(r.get("state"), names, minl):
            older = gap > _v(pb["recent_strict_days"])          # 段階39 A-7: 7 日以内は「最近の記録」、30 日以内は「今季の記録」（渡りの鳥の古い記録を「最近」と書かない）
            add({"name": n, "kind": "recent", "date": sd, "publisher": r.get("publisher") or r.get("host"), "url": r["url"], "older": older,
                 "source_class": r["source_class"], "why": why["recent_season" if older else "recent"].format(md=_md(sd), publisher=r.get("publisher") or r.get("host") or "")})
    if inat.get("enough"):                                                                    # ② この時期の記録
        period = pb["inat_period_park"].format(months=pb["months_label"].format(months="・".join(str(m) for m in inat["months"]))) if inat.get("months") \
            else pb["inat_period"].format(center=_md(inat["center"]), weeks=inat["window_weeks"], years=inat["years"])
        base = {"kind": "season", "date": str(inat["fetched_at"])[:10], "period": period, "publisher": "iNaturalist", "url": inat.get("source_url") or inat.get("site_url"),
                "source_class": "secondary"}
        if inat.get("seasonal"):
            strong = _v(pb["seasonality"]["lift_strong"])
            for x in inat["seasonal"]:
                lmin = _v(pb["seasonality"]["lift_min"])
                if x.get("basis") == "region":
                    rn = inat["region"]["name"]
                    w = (why["region_strong"] if x["lift"] >= strong else why["region"]).format(region=rn) if x["seasonal"] else why["region_year_round"]
                elif x["seasonal"]:
                    w = why["seasonal_strong"] if x["lift"] >= strong else why["seasonal"]
                elif x["lift"] is not None and x["lift"] >= lmin:
                    w = why["window_only"]           # 割合は高いが記録が少ない(季節らしさを決めない)
                else:
                    w = why["year_round"]
                add({**base, "name": x["name"], "scientific_name": x["scientific_name"], "taxon_id": x["taxon_id"], "lift": x["lift"],
                     "count": x["count"], "seasonal": x["seasonal"], "why": w})
        else:
            for x in inat.get("species") or []:
                add({**base, "name": x["name"], "scientific_name": x["scientific_name"], "taxon_id": x.get("taxon_id"), "count": x["count"],
                     "seasonal": None, "why": why["window_only"]})
    for x in f.get("season_birds") or []:                                                     # ③ 前の年の同じ時期 ④ 公園の紹介
        if x["kind"] == "past_record":
            for n in bird_names_in(x["text"], names, minl):
                add({"name": n, "kind": "last_year", "date": x["date"], "publisher": x.get("publisher"), "url": x["url"],
                     "source_class": x["source_class"], "why": why["last_year"].format(year=x["year"], md=_md(x["date"]), publisher=x.get("publisher") or "")})
    for x in f.get("season_birds") or []:
        if x["kind"] == "page":
            for n in bird_names_in(x.get("text"), names, minl):
                add({"name": n, "kind": "page", "date": x.get("checked_on"), "publisher": x.get("publisher"), "url": x.get("url"),
                     "source_class": x.get("source_class") or "official", "why": why["page"].format(publisher=x.get("publisher") or "")})
    # 一年中多い鳥(季節らしさが低い)は後ろ。最近の記録は先頭のまま
    rank = {"recent": 0, "season": 1, "last_year": 2, "page": 3}
    out.sort(key=lambda x: (rank[x["kind"]], 0 if x["kind"] != "season" or x.get("seasonal") in (True, None) else 1))
    rec = [x for x in out if x["kind"] == "recent"][:_v(pb["max_recent"])]
    out = (rec + [x for x in out if x["kind"] != "recent"])[:_v(pb["max_species"])]
    warn = []
    top = _v(pb["sea_top_n"])
    if not (f.get("bird_range") or {}).get("coastal"):
        sea = [x["name"] for x in out[:top] if x["name"] in set(pb["sea_birds"])]
        if sea:
            warn.append({"spot": f["name"], "sea_birds": sea, "note": "内陸の名所の上位に海の鳥(範囲が広すぎる合図)"})
    return out, warn


def closed_on(c, dates):
    """休園日の原文を対象の日と照らす(段階35。closures)。→ [{date, closed, facility, text, line, url}]。原文がなければ []。"""
    cl = c.get("closed")
    if not cl or not cl.get("text"):
        return []
    out = []
    for d in dates:
        ev = closures.evaluate(cl["text"], d)
        if not ev.get("facility"):
            ev["facility"] = cl.get("facility") or c.get("name")
        ev["line"] = closures.line(ev, cl.get("open_note"))
        ev["url"] = cl.get("url")
        out.append(ev)
    return out


def last_year_records(rows, dates, policy):
    """前の年の同じ時期(前後 typical.last_year_window_days 日)の状態の記録。新しい年・近い日の順(段階36。決定1の代わりの材料)。"""
    d = dates[0]
    w = _v(policy["typical"]["last_year_window_days"])
    out = []
    for r in rows:
        sd = state_date_of(r)
        if not sd:
            continue
        x = date.fromisoformat(sd)
        if x.year >= d.year:
            continue
        try:
            same = date(d.year, x.month, x.day)
        except ValueError:
            continue
        if abs((same - d).days) <= w:
            out.append({"state": r["state"], "state_norm": r.get("state_norm"), "date": sd, "year": x.year, "url": r["url"],
                        "publisher": r.get("publisher") or r.get("host"), "source_class": r["source_class"], "_gap": abs((same - d).days)})
    out.sort(key=lambda x: (-x["year"], x["_gap"], x["date"]))
    for x in out:
        x.pop("_gap")
    return out


def is_year_round(typ, policy=None):
    """段階72 第6部 2: 例年の窓が 1 年じゅう(1/1〜12/31)か。"""
    yr = (policy or load_policy())["year_round"]
    return bool(typ) and typ.get("start") == yr["start"] and typ.get("end") == yr["end"]


def typical_line(typ, c, dates, policy, last_year=None):
    """例年の時期の 1 文の材料(段階35)。例年の時期が分からないときは「分かりません」と明言し、
    代わりに今年の行事の期間か、前の年の同じ時期の記録を添える(段階36。決定1)。"""
    lab = policy["typical_labels"]
    if typ and is_year_round(typ, policy):                                 # 段階72 第6部 2: 「1/1〜12/31」は通年(咲く花は季節で変わる)
        return lab["year_round"]
    if typ:
        text = typ["text"]
        if lab.get("known_strip") and lab["known_strip"] in text:            # 段階56: 「例年の見頃: …例年10月…」のように「例年」を重ねない
            text = text.replace(lab["known_strip"], "", 1)
        return lab["known"].format(text=text)
    evs = [e for e in c.get("events") or [] if e.get("start") and e.get("end")
           and not (dates and str(e["end"]) < min(dates).isoformat())]       # 対象の日より前に終わった行事は「あります」と書かない
    evs = sorted(evs, key=lambda e: (not any(date.fromisoformat(e["start"]) <= d <= date.fromisoformat(e["end"]) for d in dates), e["start"]))
    if evs:
        e = evs[0]
        return lab["unknown_with_event"].format(name=e["name"], start=_md(e["start"]), end=_md(e["end"]))
    if last_year:
        x = last_year[0]
        return lab["unknown_with_last_year"].format(year=x["year"], md=_md(x["date"]), publisher=x.get("publisher") or "", text=x["state"])
    return lab["unknown"]


def human_inat_url(api_url):
    """iNaturalist の集計に使った問い合わせ(API)の URL → 人が開ける観察の一覧(種ごと)の URL。座標はすでに丸めてある。
    使う条件(場所・半径・期間・分類・品質)だけを写し、件数や言語の指定は写さない。作れなければ None。"""
    from urllib.parse import parse_qsl, urlencode, urlparse
    if not api_url:
        return None
    u = urlparse(api_url)
    if u.hostname != "api.inaturalist.org":
        return None
    keep = ("lat", "lng", "radius", "d1", "d2", "year", "iconic_taxa", "quality_grade")
    q = [(k, v) for k, v in parse_qsl(u.query) if k in keep]
    if not any(k == "lat" for k, _ in q):
        return None
    return "https://www.inaturalist.org/observations?" + urlencode(q + [("view", "species")])


def _kana(text):
    """比べるための形: 全角・半角をそろえ、ひらがなはカタカナに(「つばき園」と「ツバキ」を同じに)。"""
    return "".join(chr(ord(ch) + 0x60) if "ぁ" <= ch <= "ゖ" else ch for ch in unicodedata.normalize("NFKC", text or ""))


def state_with_kind(state, kind, policy=None):
    """状態の文に花の名前がなければ添える(「開花中」→「サザンカ: 開花中」)。花の名前がない記録はそのまま。"""
    if not kind or not state or _kana(kind) in _kana(state):
        return state
    return (policy or load_policy())["part_kind_label"].format(kind=kind, state=state)


def part_kind(r, kinds, known=()):
    """場所を分けた記録(part)が、どの花の記録か。分からなければ None(現況に数えない)。kinds: 名所の花の種類。known: ほかの花の名前。
    記録の kind → 状態の原文にある花の名前(「コスモス園」のような場所の名前は見ない) → 場所の言葉の花の名前(「つばき園」)。
    状態の原文に別の花の名前(コスモス園の皇帝ダリア)があれば、その花の記録(場所の名前の花にしない)。"""
    names = list(dict.fromkeys([*(kinds or []), *sorted(known)]))
    own = _kana(r.get("kind"))
    if own:
        hit = next((k for k in names if _kana(k) == own), None) or next((k for k in (kinds or []) if _kana(k) in own or own in _kana(k)), None)
        return hit or r["kind"]
    state = _kana(r.get("state"))
    for k in names:
        state = re.sub(re.escape(_kana(k)) + "[園畑苑林]", " ", state)
    for text in (state, _kana(r.get("part"))):
        hit = sorted((k for k in names if _kana(k) in text), key=lambda k: (k not in (kinds or []), -len(k)))
        if hit:
            return hit[0]
    return None


def with_part_rows(rows, c, subject, known=()):
    """名所の記録のうち、場所を分けた記録は、花の対象で、どの花か分かるものだけを残して花の印(_part_kind)を付ける。"""
    out = []
    for r in rows:
        if not r.get("part"):
            out.append(r)
            continue
        k = part_kind(r, c.get("flower_kinds") or [], known) if subject == "flowers" else None
        if k:
            out.append({**r, "_part_kind": k})
    return out


def _record_kinds(r, kinds):
    """記録が書いている花の種類(名所の花の種類のうち、記録の kind か状態の原文にあるもの)。場所を分けた記録は、その記録の花だけ。"""
    if r.get("_part_kind"):
        return {r["_part_kind"]} & set(kinds)
    text = _kana(f"{r.get('kind') or ''} {r.get('state') or ''}")
    return {k for k in kinds if _kana(k) in text}


def latest_events(listed, rows):
    """同じ名前の行事の期間は、いちばん新しく確かめた公式のもの(名所の一覧・カタログは確かめた日、記録は読んだ日)を使う
    (「コスモスまつり」が早く終わった案内で、前に読んだ期間を残さない)。始まりと終わりのそろわないものは、期間を置き換えない。
    → (名所の一覧の行事, 記録の行事)。"""
    rec = [{"name": r["event"]["name"], "start": r["event"].get("start"), "end": r["event"].get("end"), "url": r["url"],
            "publisher": r.get("publisher"), "source_class": r["source_class"], "_at": str(r.get("read_at") or "")[:10]}
           for r in rows if r.get("event")]
    best = {}
    for i, (e, at) in enumerate([(e, str(e.get("checked_on") or "")) for e in listed] + [(e, e["_at"]) for e in rec]):
        if not (e.get("start") and e.get("end")) or e.get("source_class") != "official":
            continue
        key = (at, -i)
        if e["name"] not in best or key > best[e["name"]][0]:
            best[e["name"]] = (key, (str(e["start"]), str(e["end"])))

    def keep(e):
        w = best.get(e["name"])
        return w is None or not (e.get("start") and e.get("end")) or (str(e["start"]), str(e["end"])) == w[1]
    return [e for e in listed if keep(e)], [{k: v for k, v in e.items() if k != "_at"} for e in rec if keep(e)]


def ended_kinds(c, rows, subject):
    """花の種類が 2 つ以上ある名所で、いちばんの記録が「見頃過ぎ」(「コスモスまつり終了」など)で、一部の花だけを書いているとき、
    その花を外して今の状態を選び直す(コスモスの終了でツバキを外さない)。→ (今の状態に使う記録, 終わった花の種類)。
    記録がどの花も書いていないときは、これまでどおり名所全体の状態にする。"""
    kinds = set(c.get("flower_kinds") or [])
    ended = set()
    if subject != "flowers" or len(kinds) < 2:
        return rows, ended
    while True:
        cur = best_record(rows)
        hit = _record_kinds(cur, kinds) if cur and cur.get("state_norm") == "見頃過ぎ" else set()
        if not hit or not (hit | ended) < kinds:
            return rows, ended
        ended |= hit
        rows = [r for r in rows if not (_record_kinds(r, kinds) and _record_kinds(r, kinds) <= ended)]


def fact_for(c, rows, dates, today, subject, policy, origin, cat_pol, wide=False):
    d = dates[0]
    state_rows, ended = ended_kinds(c, rows, subject)
    cur = best_record([r for r in state_rows if recent_enough(r, d, policy)])     # 古すぎる記録は今の状態にしない(記録は残す)
    fr = freshness(cur, today, subject, policy)
    listed_events, rec_events = latest_events(list(c.get("events") or []), rows)
    c = {**c, "events": listed_events}
    rec_ev_md = {(str(e["start"])[5:], str(e["end"])[5:]) for e in rec_events if e.get("start") and e.get("end")}
    for t in c.get("typical") or []:                 # 段階35: 記録から読んだ今年の行事と同じ月日の「例年の時期」も、行事の期間とみなす
        if (t.get("start"), t.get("end")) in rec_ev_md:
            t["event_derived"] = True
    real_typ = [t for t in c.get("typical") or [] if not t.get("event_derived")]
    own_kind = (cur or {}).get("_part_kind")             # 場所を分けた記録が今の状態のときは、その花(か花の指定のない)例年の時期だけ
    typ = next((t for t in real_typ if t.get("start") and t.get("kind") not in ended
                and not (own_kind and t.get("kind") and _kana(t["kind"]) != _kana(own_kind))), None)
    not_typ = (policy.get("typical") or {}).get("record_not_typical_words") or []
    typ_row = next((r for r in sorted(state_rows, key=lambda r: r["read_at"], reverse=True)
                    if r.get("typical") and not any(w in r["typical"] for w in not_typ)), None)
    if typ is None and typ_row:
        w = parse_typical(typ_row["typical"], policy)
        if w:                                    # 段階35: 出所は、その「例年の見頃」を書いた記録の発行元(名所の最新の記録の発行元ではない)
            typ = {"text": typ_row["typical"], "start": w[0], "end": w[1], "publisher": typ_row.get("publisher") or typ_row.get("host"),
                   "url": typ_row["url"], "source_class": typ_row["source_class"]}
    rel = _relation(cur, typ, d, policy)
    evs = _event_hits(c, dates)
    evs += [e for e in rec_events if e.get("start") and e.get("end") and any(date.fromisoformat(e["start"]) <= x <= date.fromisoformat(e["end"]) for x in dates)
            and e["name"] not in {v["name"] for v in evs}]
    near = _v(policy["order"]["near_days"])
    st = cur["state_norm"] if cur else None
    order_map = (policy["states"].get(subject) or {}).get("order") or {}
    covers = bool(typ) and _covers(typ, d)
    covers_near = bool(typ) and _covers(typ, d, near)
    start_states = {k for k, v in order_map.items() if v in (0, 1)} - {"青葉"} if subject == "autumn_leaves" else {k for k, v in order_map.items() if v == 0}
    if st == "見頃" or (covers and st in (None, policy["unknown_state"])):
        tier = 1
    elif st in start_states and covers_near:
        tier = 2
    elif evs and subject == "flowers" and st in (None, policy["unknown_state"], *start_states):
        tier = 2                                 # 段階35: 例年の時期が分からなくても、対象の日に行事がある花の名所
    else:
        tier = 3
    if fr["class"] == "fresh":
        ev_rank = "fresh_official" if cur["source_class"] == "official" else "fresh_secondary"
    elif cur is not None:
        ev_rank = "stale"
    else:
        ev_rank = "typical_only"
    avoid = None
    if st == "見頃過ぎ":
        avoid = "past"
    elif ((subject == "autumn_leaves" and st == "青葉") or (subject == "flowers" and st == "見頃前")) and typ and typ.get("start") \
            and not covers_near and rel == "before_peak":
        avoid = "too_early"
    elif typ and typ.get("start") and rel == "after_peak" and st is None:
        avoid = "past"
    dist = _distance(c, origin, cat_pol, wide)
    reasons = []
    if st == "見頃" and fr["class"] == "fresh":
        reasons.append("peak_now")
    if st in start_states and rel in ("before_peak", "in_peak"):
        reasons.append("coming")
    if covers:
        reasons.append("typical_overlaps")
    if evs:
        reasons.append("event")
    current = None
    if cur:
        current = {"state": cur["state_norm"], "state_raw": cur["state"], "state_date": cur.get("state_date"), "read_at": cur["read_at"],
                   "publisher": cur.get("publisher") or cur.get("host"), "url": cur["url"], "source_class": cur["source_class"],
                   "freshness": fr["class"], "freshness_label": fr["label"], "age_days": fr["age_days"],
                   "confidence_label": _confidence_label(cur)}
        current["display"], current["symbol_only"] = state_display(cur["state"], current["publisher"], policy)
        if cur.get("_part_kind"):
            current["part"], current["kind"] = cur["part"], cur["_part_kind"]
            current["display"] = state_with_kind(current["display"], cur.get("kind") or cur["_part_kind"], policy)
        if cur.get("embedded_post"):                      # 公式ページに載った発行元の投稿の印は、候補の現況の文にも付ける
            current["embedded_post"] = cur["embedded_post"]
        if is_late_peak(subject, cur["state"], policy):
            current["late_peak"] = True
    pubs = _publishers(c, rows)
    out = {"id": c["id"], "name": c["name"], "aliases": c.get("aliases") or [], "point": c.get("point"), "city": c.get("city"), "prefecture": c.get("prefecture"), "area": c.get("area"),
            "elevation_m": c.get("elevation_m"), "elevation_note": c.get("elevation_note"), "spot_kind": c.get("spot_kind"),
            "current": current, "current_unknown": cur is None,
            "history": [{"state": r["state_norm"], "state_raw": r["state"], "state_date": r.get("state_date"), "publisher": r.get("publisher"),
                         "url": r["url"], "source_class": r["source_class"]} for r in sorted(rows, key=lambda r: (basis_date(r), r["read_at"]), reverse=True)[1:4]],
            "typical": [{**{k: t.get(k) for k in ("text", "kind", "start", "end", "publisher", "url", "year", "source_class", "publisher_official")},
                         **({"text_thirds": t["text_thirds"]} if t.get("text_thirds") and t["text_thirds"] != t.get("text") else {})} for t in real_typ]   # 段階81 第1部 1
                       + ([] if not typ or typ in real_typ else [typ]),
            "event_periods_not_typical": [{k: t.get(k) for k in ("text", "kind", "start", "end", "publisher", "url", "year")}
                                          for t in c.get("typical") or [] if t.get("event_derived")],
            "typical_line": typical_line(typ, {"events": list(c.get("events") or []) + rec_events}, dates, policy,
                                         last_year=last_year_records(rows, dates, policy)) if subject != "birds" else None,
            # 段階36(決定1): 例年の時期が分からない候補の印と代わりの材料。候補からは外さない
            "typical_unknown": subject != "birds" and typ is None,
            "typical_alternatives": None if subject == "birds" or typ is not None else {
                "events": [{k: e.get(k) for k in ("name", "start", "end", "url", "publisher", "source_class")}
                           for e in list(c.get("events") or []) + rec_events if e.get("start") and e.get("end")],
                "last_year": last_year_records(rows, dates, policy),
                "event_periods_not_typical": [{k: t.get(k) for k in ("text", "start", "end", "publisher", "url", "year")}
                                              for t in c.get("typical") or [] if t.get("event_derived")]},
            "practical": [{"text": r["practical"], "publisher": r.get("publisher"), "url": r["url"], "state_date": r.get("state_date")}
                          for r in rows if r.get("practical") and r.get("source_class") == "official"][:2],
            "notices": [{"text": r["notice"], "date": r.get("state_date"), "url": r["url"], "publisher": r.get("publisher")} for r in rows
                        if r.get("notice") and r.get("source_class") == "official"][:2],
            "typical_from_records": [{"text": r["typical"], "publisher": r.get("publisher"), "url": r["url"], "source_class": r["source_class"],
                                      "read_at": r["read_at"]} for r in rows if r.get("typical")],
            "events": evs, "relation": rel, "relation_label": policy["relation_labels"][rel],
            "distance_km": dist, "reasons": reasons, "tier": tier, "evidence": ev_rank, "reference_count": len(pubs), "publishers": pubs,
            "avoid": avoid, "hours": c.get("hours"), "closed": c.get("closed"), "birds_note": c.get("birds_note"),
            "closed_on": closed_on(c, dates),
            "flower_kinds": c.get("flower_kinds") or [], "tree_species": c.get("tree_species") or [], "pages": c.get("pages") or [], "_order": order_map.get(st, -1) if st else -1}
    if subject == "birds":
        out["season_birds"] = season_birds(c, rows, dates, policy)
        out["bird_area"] = c.get("bird_area")
        out["bird_range"] = c.get("bird_range")
        out["_rows"] = rows
    return out


def short_state(text, policy, word=None):
    """段階67 第3部 3・4: 状態の原文 → 短い状態の語(30字以内)。日付の言い方を除き、最初の文だけにし、「です」「ます」を外す。
    word(凡例の語)があれば「凡例の語 1 つ」と短い語の組(同じ語を含むなら短い語だけ)。長すぎれば凡例の語だけ(なければ None)。"""
    c = policy.get("short_state") or {}
    if not c:
        return text
    mx = _v(c["max_chars"])
    t = re.sub(c["date_re"], "", str(text or "")).strip(" 　、")
    if c.get("lead_particle_re") and t != str(text or "").strip(" 　、"):          # 段階77: 日付を除いたときだけ、頭に残った助詞を外す
        t = re.sub(c["lead_particle_re"], "", t)
    t = re.split("[" + c["clause_end"] + r"\n]", t, maxsplit=1)[0].strip(" 　、")
    t = re.sub(r"[ 　]{2,}", " ", t)
    if word:
        rest = t[len(word):].strip(" 　、") if t.startswith(word) else t
        rest = re.sub(c["tail_re"], "", rest).strip(" 　、")            # 凡例の語に添える語は「です」「ます」を外す
        if not rest or rest == word:
            return word
        if not t.startswith(word) and (word in t or word[:2] in t):
            return t if len(t) <= mx else word
        unknown = policy["unknown_state"]
        is_state = any(normalize(sj, rest, policy) != unknown for sj in ("autumn_leaves", "flowers")) or re.search(c["degree_re"], rest)
        if not is_state:                                   # 状態の語でない原文(「山肌が美しい」)は写さない。凡例の語だけ
            return word
        out = c["pair"].format(word=word, rest=rest)
        return out if len(out) <= mx else word
    if not t:
        return None
    if len(t) <= mx:
        return t
    cut = max((i for i, ch in enumerate(t[:mx]) if ch in c.get("list_sep", "、・,")), default=-1)     # 列挙は区切りの前まで
    if cut > 0:
        head = t[:cut]
        opens = [i for i, ch in enumerate(head) if ch in "(（"]
        if opens and head.count("(") + head.count("（") > head.count(")") + head.count("）"):      # 段階77: 閉じない括弧を残さない
            head = head[:opens[-1]].rstrip(" 　、")
        return head or None
    return None


def dated_short(raw, short, policy):
    """段階81 第1部 4: 状態の原文の頭の日付が次の語にかかる(「10/21の活動で13種…」)とき、短い語(「活動で13種…」)の頭に
    日付を戻す(「10月21日の活動で13種…」)。それ以外は短い語のまま。state_display が使う(答えの文で「…では活動で13種」と崩れないように)。"""
    c = (policy or {}).get("short_state") or {}
    raw = str(raw or "").strip(" 　、")
    if not short or not c.get("modifier_date"):
        return short
    m0 = re.match(r"(?:" + c["date_re"] + r")の", raw)
    md = re.search(r"(\d{1,2})[/月](\d{1,2})", m0.group(0)) if m0 else None
    if not md or not raw[m0.end():].startswith(short[:2]) or short.startswith(tuple("0123456789")):
        return short
    return c["modifier_date"].format(m=int(md.group(1)), d=int(md.group(2))) + short


def state_display(raw, publisher, policy):
    """段階57 第4部: 状態の原文 → 答えに出す語、記号だけで読めないか。凡例のある発行元の記号は語に直す。
    段階67 第3部 3・4: 凡例の語 1 つと短い状態の語(30字以内)にする(記号・日付・2文目以降の原文は出さない)。"""
    disp, sym = _state_display(raw, publisher, policy)
    if sym or disp is None:
        return disp, sym
    legend_word = getattr(_state_display, "_word", None)
    short = short_state(disp, policy, legend_word)
    if short is None:
        return None, True
    if not legend_word:                                  # 段階81 第1部 4: 「10/21の活動で13種」→「10月21日の活動で13種」(「活動で13種」と崩さない)
        dated = dated_short(disp, short, policy)
        if len(dated) <= _v((policy.get("short_state") or {})["max_chars"]):
            short = dated
    return short, False


def _state_display(raw, publisher, policy):
    _state_display._word = None
    cfg = policy.get("state_symbols") or {}
    chars = cfg.get("chars") or ""
    text = (raw or "").strip()
    if not text or not any(ch in text for ch in chars):
        return raw, False
    legend = next((m for p, m in (cfg.get("by_publisher") or {}).items() if p in (publisher or "")), None)
    m = re.search(f"([{chars}])[ 　]?([ぁ-んァ-ヶ一-龠].*)$", text)
    if m:                                                        # 語が続く記号: 凡例があれば語に直す。なければ原文のまま(「◎ 真っ盛り」)
        if not legend or m.group(1) not in legend:
            return raw, False
        word, rest = legend[m.group(1)], m.group(2)
        _state_display._word = word
        return rest, False
    if not legend:
        return None, True
    if text[:1] in legend and not any(ch in text[1:] for ch in chars):        # 段階67: 先頭の記号 1 つは凡例の語にして、残りを短い語に
        _state_display._word = legend[text[0]]
        return text[1:].strip(" 　"), False
    for ch, word in legend.items():
        text = text.replace(ch, word)
    return (None, True) if any(ch in text for ch in chars) else (text, False)


def practical_for_dates(items, dates, policy):
    """段階57 第4部: 実用情報のうち、対象の日ではない日の開園時間を、当日は公式ページで確認する文に置き換える。"""
    cfg = policy.get("practical_other_day") or {}
    if not cfg:
        return items
    days = {(d.month, d.day) for d in dates}
    out = []
    for p in items:
        m = re.search(cfg["pattern"], p.get("text") or "")
        out.append({**p, "text": cfg["replace"]} if m and (int(m.group(1)), int(m.group(2))) not in days else p)
    return out


def _confidence_label(rec):
    """公式でない情報(source_class: secondary)の確度ラベル(段階46)。紹介・予報の台帳(data/sources/secondary/)にあるホストは台帳のラベル、
    なければ「紹介サイト(公式ではない)」。公式の情報は None。"""
    if rec.get("source_class") != "secondary":
        return None
    from . import sources
    return sources.secondary_label(rec.get("url"), rec.get("subject") or "autumn_leaves")


def facts(subject, *, region=None, dates, now, origin=None, env=None, policy=None, spots_doc=None, catalogs=None, with_alternatives=True, wide=False):
    """地域の質問の答えの材料。記録が古くても空でも、例年の時期で候補を出す。wide: 「遠くても」の質問(段階74。座標のない名所も市区町村の代表点で測る)。"""
    policy = policy or load_policy()
    cat_pol = catalog_mod.load_policy()
    origin = origin or cat_pol["range_limit"]["default_origin"]
    reg = resolve(region, origin, policy)
    today = now.date()
    cands = all_candidates(subject, policy, spots_doc, catalogs)
    recs = read_records(subject, env, policy)
    if subject == "flowers":     # 本人の決定(2026-11-28): 場所を分けた記録は、その記録の花の現況としてだけ数える(利用者の記録は数えない)
        recs = [r for r in read_records(subject, env, policy, include_detail=True) if r.get("source_class") != "user"]
    by_c, rest = assign_records(recs, cands, policy, env)
    known_kinds = {k for x in cands for k in x.get("flower_kinds") or []} | {r["kind"] for r in recs if r.get("kind")}
    by_c = {x["id"]: with_part_rows(by_c[x["id"]], x, subject, known_kinds) for x in cands}
    rest = [r for r in rest if not r.get("part")]            # 一覧にない名所の、場所を分けた記録は、名所全体の現況にしない
    extra = {}
    for g in merge_extras(rest, merge_cfg(policy)):   # 一覧にない名所の記録もカタログ外として残す(表記ゆれは 1 つにまとめる)
        k = _key(g["name"])
        x = extra.setdefault(k, {"id": "extra-" + k, "subject": subject, "name": g["name"], "city": g["city"],
                                 "aliases": [n for n in g["names"] if n != g["name"]],
                                 "prefecture": None, "area": None,
                                 "typical": [], "events": [], "pages": [], "outside_list": True, "rows": []})
        x["rows"] += g["rows"]
        for r in g["rows"]:
            x["prefecture"] = x["prefecture"] or r.get("prefecture")
            x["area"] = x["area"] or r.get("area")
        if x["prefecture"] is None:                            # 段階62 第2部: 記録の市区町村・発行元が都県の名前で始まれば、その都県(東京の計画に神奈川の山が入った不具合)
            x["prefecture"] = prefecture_from_text(g["city"], *[r.get("city") for r in g["rows"]], *[r.get("publisher") for r in g["rows"]])
        if x["prefecture"] is None:                            # 段階73 第3部: 市区町村の代表点の表(guide/places.yaml)に都県があれば、その都県(長野県の答えに飯能市の天覧山が入った不具合)
            x["prefecture"] = prefecture_of_city(g["city"], *[r.get("city") for r in g["rows"]])
    all_f = [fact_for(c, by_c[c["id"]], dates, today, subject, policy, origin, cat_pol, wide) for c in cands]
    cat_ref = {c["id"]: c.get("catalog_ref") for c in cands if c.get("catalog_ref")}
    for x in extra.values():
        if x["prefecture"] is None and x["area"] is None and len(reg["prefectures"]) == 1 and not reg["areas"]:
            x["prefecture"] = reg["prefectures"][0]         # 都道府県 1 つだけの地域で、記録に場所の手がかりがないとき(従来どおり。複数の都県では、どれか分からないので入れない)
        f = fact_for(x, x["rows"], dates, today, subject, policy, origin, cat_pol, wide)
        f["outside_list"] = True
        all_f.append(f)
    ev_rank = policy["order"]["evidence_rank"]

    def sort_key(f):
        return (f["tier"], ev_rank[f["evidence"]], -f["_order"] if f["tier"] == 3 else 0, -f["reference_count"],
                f["distance_km"] if f["distance_km"] is not None else float("inf"), f["id"])
    inreg = [f for f in all_f if in_region({"prefecture": f["prefecture"], "area": f["area"]}, reg, f["distance_km"], cat_pol["range_limit"]["max_km"])]
    rec_f = sorted([f for f in inreg if not f["avoid"]], key=sort_key)
    avoid = sorted([f for f in inreg if f["avoid"]], key=lambda f: (f["avoid"], f["id"]))
    nearby = []
    if len(rec_f) < _v(policy["min_candidates"]):
        rng = cat_pol["range_limit"]["max_km"]
        nearby = sorted([f for f in all_f if f not in inreg and not f["avoid"] and f["distance_km"] is not None and f["distance_km"] <= rng],
                        key=lambda f: (f["tier"], f["distance_km"]))[: _v(policy["min_candidates"])]
        for f in nearby:
            f["out_of_region"] = True
    with_rec = [f for f in inreg if f["current"]]
    max_order = max((f["_order"] for f in with_rec), default=-1)
    for f in rec_f:
        if f["current"] and f["_order"] == max_order and max_order > 0:
            f["reasons"].insert(0, "most_advanced")
    dk = [f for f in rec_f if f["distance_km"] is not None]
    for f in sorted(dk, key=lambda f: f["distance_km"])[:_v(policy["min_candidates"])]:
        f["reasons"].append("near")
    for f in all_f:                                        # 段階53: まつり・イベント（主催者が設定した期間。現況とは別の行）
        _today = now.date() if hasattr(now, "date") else now
        f["festivals"] = [x for x in festivals_mod.for_spot(f["id"], _today, subject=subject, tags={"city": f.get("city")})
                          if festival_on_dates(x, dates)]          # 段階67 第2部・第3部: 同じ町のまつり・対象の合うもの・対象の日に関係するものだけ
        prac = festivals_mod.practical_for(f["id"], _today)
        ref = cat_ref.get(f["id"])
        if ref and ref != f["id"]:                         # 2026-12-15: カタログの名所を参照する観察の名所(東京港野鳥公園)は、カタログの id の実用情報も使う
            prac += [x for x in festivals_mod.practical_for(ref, _today) if x not in prac]
        f["practical"] = practical_for_dates((f.get("practical") or []) + prac, dates, policy)      # 段階53 第4部: 読めた公式ページの実用情報
    range_warnings = []
    if subject == "birds":
        inat_cache = {}
        for f in all_f:
            a = f.get("bird_area")
            k = (a, f.get("prefecture"))
            if a and k not in inat_cache:
                inat_cache[k] = inat_season(a, dates[0], now, env, prefecture=f.get("prefecture"))
            f["inat"] = inat_cache.get(k) if a else None
            f["season_line"] = season_line(f, policy)
            f["season_unknown"] = f["season_line"] == policy["birds"]["season_labels"]["unknown"]      # 段階36(決定1): 野鳥の R4 の「分からない」の印
            if f["inat"] and f["inat"].get("enough"):
                f["reasons"].append("inat_season")
            for k in ("relation", "relation_label"):          # 野鳥には「例年の見頃」の関係を出さない(この時期に見られる鳥で書く)
                f[k] = None
            f["park_birds"], w = park_birds(f, f.get("_rows") or [], dates, policy)       # 段階38: 公園ごとに見られる鳥
            dated = sorted([r for r in f.get("_rows") or [] if state_date_of(r)], key=lambda r: (state_date_of(r), r["read_at"]), reverse=True)
            f["latest_dated"] = {"state_raw": dated[0]["state"], "state_date": state_date_of(dated[0]), "url": dated[0]["url"],
                                 "publisher": dated[0].get("publisher") or dated[0].get("host"), "source_class": dated[0]["source_class"],
                                 "recent": 0 <= (dates[0] - date.fromisoformat(state_date_of(dated[0]))).days <= _v(policy["park_birds"]["recent_days"])} if dated else None
            range_warnings.extend(w)
    if subject == "birds":                            # 段階38: 公園ごとの鳥の材料(最近の記録・この時期の記録)がある名所を先に(同じなら今の並び)
        rec_f.sort(key=lambda f: 0 if any(x["kind"] in ("recent", "season") for x in f.get("park_birds") or []) else 1)
    for f in all_f:
        f["reason_labels"] = [policy["reason_labels"][r] for r in f["reasons"]]
        if f["avoid"]:
            f["avoid_label"] = policy["avoid_reasons"][f["avoid"]]
        f.pop("_order", None)
        f.pop("_rows", None)
    alts = []
    if with_alternatives and subject == "autumn_leaves":
        fl = facts("flowers", region=region, dates=dates, now=now, origin=origin, env=env, policy=policy, spots_doc=spots_doc,
                   catalogs=None if catalogs is None else {"flowers": catalogs.get("flowers", {"entries": []})}, with_alternatives=False)
        alts = [{"name": f["name"], "city": f["city"], "events": f["events"], "typical": f["typical"][:1], "current": f["current"]}
                for f in fl["candidates"] if f["events"]]
    states = {}
    for f in with_rec:
        states[f["current"]["state"]] = states.get(f["current"]["state"], 0) + 1
    srcs = sorted({u for f in inreg + nearby for u in ([f["current"]["url"]] if f["current"] else []) + [t["url"] for t in f["typical"] if t.get("url")]})
    as_of = sorted({f["current"]["state_date"] for f in with_rec if f["current"]["state_date"]})
    return {"schema": "ikimono-observations-facts/1", "subject": subject, "subject_label": policy["subject_labels"][subject],
            "region": reg["name"], "region_resolved": reg["resolved"], "origin": origin, "dates": [x.isoformat() for x in dates],
            "now": now.isoformat(), "candidates": rec_f, "avoid": avoid, "nearby_out_of_region": nearby, "alternatives": alts,
            "summary": {"candidate_count": len(rec_f), "with_record": len(with_rec), "states": states, "state_dates": as_of,
                        "any_fresh": any(f["current"]["freshness"] == "fresh" for f in with_rec),
                        "any_official": any(f["current"]["source_class"] == "official" for f in with_rec)},
            "source_urls": srcs, **({"range_warnings": range_warnings} if subject == "birds" else {})}


def self_check(text, policy=None):
    policy = policy or load_policy()
    return [w for w in policy["forbidden_terms"] if w in text]


# ---- CLI ----

def _dates(a, now):
    if a.date:
        return [date.fromisoformat(x) for x in a.date]
    return S.next_weekend(now)


def _inat_refresh_cli(a, http_get=None, clock=None):
    import os
    from . import livegate
    if a.max_requests is None or a.max_requests < 1:
        print("--max-requests (1 以上)が必要です", file=sys.stderr)
        return 4
    budget = None
    if http_get is None:                                   # 偽の http_get を注入したテストは実通信にならない。本物の通信は常にゲートを通る
        if not livegate.live_allowed():
            print(livegate.refusal(), file=sys.stderr)
            return 4
        # 段階38(利用者の決定 2026-11-01): 計測フック(BIYORI_REQ_LOG)がなければ、自前の上限(netbudget)の下で取る
        from . import netbudget
        from .config import load_config
        budget = netbudget.Budget("inat_counts", load_config()["live"]["allowed_hosts_by_subject"]["birds"],
                                  min(a.max_requests, _v(_inat_policy()["max_requests_per_question"])),
                                  load_policy()["fetch_limits"]["same_host_interval_s"])
    now = S.parse_now(a.now)
    dates = _dates(a, now)
    pl = None
    if a.area:
        ids = a.area
    else:
        pl = plan("birds", region=a.region, dates=dates, now=now, origin=a.origin)["inat_refresh"]
        ids = [x["area"] for x in pl["areas"]]
    out = inat_refresh(ids, dates[0], now, max_requests=a.max_requests, http_get=http_get, clock=clock, budget=budget) if ids else \
        {"requests": 0, "max_requests": a.max_requests, "fetched": [], "deferred": [], "errors": []}
    if pl is not None:
        out["planned"] = pl
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 5 if out["errors"] else 0


def main(argv=None, http_get=None, clock=None):
    ap = argparse.ArgumentParser(prog="observations")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record", help="読んだ事実を記録に追記する(IKIMONOBIYORI_DATA_DIR の下。ホストでは拒否しない)")
    r.add_argument("--batch", required=True)
    for name in ("refresh", "plan", "facts"):
        p = sub.add_parser(name)
        p.add_argument("--subject", required=True)
        p.add_argument("--region")
        p.add_argument("--date", action="append")
        p.add_argument("--now", required=True)
        p.add_argument("--origin")
        if name == "refresh":
            p.add_argument("--plan", action="store_true", required=True, help="取りに行く対象を出す(読むのは窓口のエージェント)")
    n = sub.add_parser("normalize")
    n.add_argument("--subject", required=True)
    n.add_argument("--state", required=True)
    ir = sub.add_parser("inat-refresh", help="野鳥の区域の iNaturalist の集計を取り直す(段階36。実通信。BIYORI_ALLOW_LIVE=1・計測フック・--max-requests が必要)")
    ir.add_argument("--region")
    ir.add_argument("--date", action="append")
    ir.add_argument("--now", required=True)
    ir.add_argument("--origin")
    ir.add_argument("--max-requests", type=int, required=True)
    ir.add_argument("--area", action="append", help="区域 ID(省略時は refresh --plan の inat_refresh.areas の順)")
    a = ap.parse_args(argv)
    if a.cmd == "inat-refresh":
        return _inat_refresh_cli(a, http_get=http_get, clock=clock)
    if a.cmd == "record":
        batch = json.loads(Path(a.batch).read_text(encoding="utf-8"))
        out = record(batch if isinstance(batch, list) else [batch])
        out.pop("records")
        warn = count_only_warning(batch)                  # 2026-12-16(本人の決定 4 番): 数だけの状態は警告だけ(止めない)
        if warn:
            print(warn, file=sys.stderr)
            out["warnings"] = [warn]
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 1 if out["rejected"] else 0
    if a.cmd == "normalize":
        print(normalize(a.subject, a.state))
        return 0
    now = S.parse_now(a.now)
    dates = _dates(a, now)
    if a.cmd in ("refresh", "plan"):
        out = plan(a.subject, region=a.region, dates=dates, now=now, origin=a.origin)
    else:
        out = facts(a.subject, region=a.region, dates=dates, now=now, origin=a.origin)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
