"""聞かれた名所の今年の現況を、場所ごと・出どころごとに資料に並べる(指示書 docs/current-status-instructions.md 第 2〜6 部)。

- 第 2 部: 記録の任意の項目 part(どのあたりか。ページ・利用者の言葉を短くそのまま)。part のある記録・利用者の記録は、
  順位・候補の current_state に使わない(observations.read_records の既定で外す)。資料の事実と、聞かれた名所の節にだけ出す。
- 第 3 部: 出どころの区分 user(利用者が現地で確認した記録。URL なし)。決まった言い方で事実にし、見ていない所(unseen)を「確認していない」と出す。
- 第 4 部: 聞かれた名所に「新しい」今年の現況が 1 件も無ければ、research.targets に kind: current_status の対象を出す。
- 第 5 部: 同じ場所で 14 日以内に状態の語が違う事実を「ばらつき」として並べる(消さない)。
- 照合(第 2・3・5・6 部の決まり)は guide_verify から current_status_errors を呼ぶ。
値と語は data/ask/guide_mode.yaml の current_status。新しい値を作らない(今ある記録を指すだけ)。通信しない。"""
import json
import re
from datetime import date, datetime, timedelta

from .paths import data_path

NL = "\n"


def _v(x):
    return x["value"] if isinstance(x, dict) and "value" in x else x


def cfg(c=None):
    if c is None:
        from . import guide_brief as GB
        c = GB.cfg()
    return c.get("current_status") or {}


def on(c=None, part=None):
    C = cfg(c)
    if not C.get("enabled"):
        return False
    return True if part is None else bool((C.get(part) or {}).get("enabled"))


def _md(iso):
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (TypeError, ValueError):
        return None
    return f"{d.month}/{d.day}"


def _jp_md(iso):
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (TypeError, ValueError):
        return None
    return f"{d.month}月{d.day}日"


# ---- 聞かれた名所 ----

def _base(name):
    return re.split(r"[(（]", name or "")[0].strip()


def asked_places(question, cands, c, named=()):
    """質問が名前を挙げた山(guide_brief._asked_mountains)と、質問の場所の語と名前が同じ候補。→ [{name, names, site_ref, cands, subjects}]。
    named: 名所の表の名前で読んだ場所(guide_brief.named_places。2026-12-16)。括弧の前の名前が同じ候補も聞かれた名所にする。
    地域・エリアだけの質問は対象にしない。"""
    from . import guide_brief as GB
    from . import observations as O
    from . import research as RS
    ix = GB._place_index()
    out = []
    by_ref = {}
    for n, ref in ix["mountains"].items():
        by_ref.setdefault(ref, set()).add(n)
    for ref in GB._asked_mountains(question, ix):
        ids = {eid for g in GB._mountain_groups(ref, ix) for eid in g}
        rows = [r for r in cands if (r.get("place_id") or "").split(":", 1)[-1] in ids]
        names = set(by_ref.get(ref) or ()) | {_base(n) for n in by_ref.get(ref) or ()}
        for r in rows:
            names |= {r.get("name"), *(r.get("merged_from") or [])}
        base = sorted({_base(n) for n in by_ref.get(ref) or () if _base(n)}, key=len)
        out.append({"name": base[0] if base else sorted(names)[0], "names": sorted(x for x in names if x), "site_ref": ref,
                    "ids": sorted(ids), "cands": rows})
    words = RS.question_places(question)
    taken = {O._key(n) for p in out for n in p["names"]}
    for r in cands:
        k = O._key(r.get("name"))
        if k and k not in taken and (any(O._key(w) == k for w in words) or any(r in GB._named_rows(x["name"], [r]) for x in named)):
            out.append({"name": r["name"], "names": sorted({r["name"], *(r.get("merged_from") or [])}), "site_ref": None,
                        "ids": [(r.get("place_id") or "").split(":", 1)[-1]] if r.get("place_id") else [], "cands": [r]})
            taken.add(k)
    return out


def _subjects(cond, policy):
    s = [x for x in (cond.get("subjects") or []) if x in policy["subjects"]]
    return s or list(policy["subjects"])


def _matches(rec, place, policy):
    from . import observations as O
    if rec.get("spot") and rec["spot"] in place["ids"]:
        return True
    k = O._key(rec.get("name"))
    return bool(k) and any(O._key(n) == k for n in place["names"])


def _this_year(rec, now):
    from . import observations as O
    sd = O.state_date_of(rec)
    y = (sd or rec.get("read_at") or "")[:4]
    return y == str(now.year)


def place_records(place, cond, now, env=None, policy=None):
    """聞かれた名所の今年の現況の記録(part のある記録・利用者の記録も)。状態のない記録(名所の登録・行事)は除く。"""
    from . import observations as O
    policy = policy or O.load_policy()
    out = []
    for sj in _subjects(cond, policy):
        for r in O.read_records(sj, env, policy, include_detail=True):
            if not r.get("state") or r.get("event") or not _matches(r, place, policy) or not _this_year(r, now):
                continue
            out.append({**r, "subject": r.get("subject") or sj})
    return out


# ---- 資料に足す事実 ----

def post_mark(rec, c=None):
    """指示書 open-question-breadth の続き 第3部: 公式ページに載った発行元の投稿の記録の印(状態の後ろに添える)。印の無い記録は空。"""
    ep = rec.get("embedded_post")
    if not isinstance(ep, dict):
        return ""
    L = cfg(c)["post"]
    return L["mark_inferred" if ep.get("posted_on_inferred") else "mark"].format(md=_md(ep.get("posted_on")) or "")


def _flower_state(rec, state):
    """場所を分けた花の記録の状態の文には、花の名前を添える(記録の kind。文にあれば添えない)。"""
    from . import observations as O
    return O.state_with_kind(state, rec.get("kind")) if rec.get("part") and rec.get("subject") == "flowers" else state


def _fact_content(rec, place, C):
    L = C["lines"]
    st = _flower_state(rec, rec.get("state") or "") + post_mark(rec)
    pub = rec.get("publisher") or ""
    where = place["name"] + (f"の{rec['part']}" if rec.get("part") else "")
    from . import observations as O
    sd = O.state_date_of(rec)
    if rec.get("source_class") == "user":
        return L["user"].format(date=_jp_md(sd) or L["no_date"], where=where, state=st)
    label = f"{place['name']}({rec['part']})" if rec.get("part") else f"{place['name']}({L['whole']})"
    if sd:
        return L["dated"].format(label=label, state=st, md=_md(sd), publisher=pub)
    return L["undated"].format(label=label, state=st, publisher=pub)


def _existing_current(F_rows, place):
    names = set(place["names"])
    return [f for f in F_rows if f.get("kind") == "current" and f.get("place") in names]


def add_facts(F, question, cond, cands, now, env, c, named=()):
    """聞かれた名所の記録を事実に足し(既にある 1 件は指すだけ)、→ {places: [...]}(資料の current_status の元)。"""
    from . import observations as O
    C = cfg(c)
    policy = O.load_policy()
    places = asked_places(question, cands, c, named)
    out = []
    for p in places:
        recs = place_records(p, cond, now, env, policy)
        have = _existing_current(F.rows, p)
        rows = []
        for f in have:
            rows.append({"fact": f["id"], "part": None, "state": (f.get("fields") or {}).get("state"), "state_date": f.get("observed"),
                         "publisher": f.get("source"), "source_class": f.get("source_class"), "url": f.get("url"),
                         "state_norm": (f.get("fields") or {}).get("state_norm"), "subject": None})
        recs.sort(key=lambda r: (O.state_date_of(r) or "", r.get("read_at") or ""), reverse=True)
        seen = set()
        newest = []
        for r in recs:                                      # 同じ発信元・同じ場所・同じ区分は、いちばん新しい発信だけ(古い発信は記録に残る)
            k = (r.get("publisher") or r.get("url"), r.get("part") or None, r.get("source_class"), r.get("subject"))
            if k not in seen:
                seen.add(k)
                newest.append(r)
        for r in newest:
            sd = O.state_date_of(r)
            same = next((x for x in rows if not r.get("part") and r.get("source_class") != "user" and x["url"] == r.get("url")
                         and (x["state_date"] or None) == (sd or None) and (x["state"] or "") in (r.get("state") or "")), None)
            if same:
                continue
            fr = F.add("current", _fact_content(r, p, C), place=p["name"], source=r.get("publisher") or (C["lines"]["user_source"] if r.get("source_class") == "user" else None),
                       url=r.get("url"), source_class=r.get("source_class"), observed=sd, read_at=r.get("read_at"),
                       extra={"state": r.get("state"), "state_norm": r.get("state_norm"), "part": r.get("part"),
                              **({"unseen": r["unseen"]} if r.get("unseen") else {}),
                              "freshness": O.freshness(r, now.date(), r["subject"], policy)["label"] if sd else C["lines"]["fresh_unknown"]})
            if fr is None:
                continue
            if r.get("source_class") == "user":
                fr["source_class"] = "user"
            rows.append({"fact": fr["id"], "part": r.get("part"), "state": r.get("state"), "state_date": sd,
                         "publisher": fr.get("source"), "source_class": fr.get("source_class"), "url": r.get("url"),   # 区分は資料の事実と同じ(ホストで決まる)
                         "state_norm": r.get("state_norm"), "subject": r["subject"],
                         **({"unseen": r["unseen"]} if r.get("unseen") else {})})
        rows.sort(key=lambda x: (x.get("state_date") or ""), reverse=True)
        out.append({"place": p, "rows": rows})
    return out


def _fresh(row, now, policy, subjects):
    from . import observations as O
    sd = row.get("state_date")
    if not sd or row.get("source_class") == "user":       # 利用者の記録は、調べるかどうかの数に入れない(発信元の現況は調べる。仮置き)
        return False
    try:
        age = (now.date() - date.fromisoformat(str(sd)[:10])).days
    except ValueError:
        return False
    sj = row.get("subject") or (subjects[0] if subjects else None)
    lim = (policy["freshness"]["fresh_days"] or {}).get(sj)
    if lim is None:
        lim = min(policy["freshness"]["fresh_days"].values())
    return age <= lim


# ---- 第 5 部: ばらつき ----

def _differs(a, b, unknown):
    if a.get("source_class") == "user" or b.get("source_class") == "user":
        return False                                           # 利用者の言葉は比べずに並べるだけ
    na, nb = a.get("state_norm") or unknown, b.get("state_norm") or unknown
    if na == unknown and nb == unknown:
        return False                                           # 辞書に無い言い方どうしは比べない
    if na != unknown and nb != unknown:
        return na != nb
    return (a.get("state") or "") != (b.get("state") or "")      # 片方だけ辞書に無い: 原文が違えば違うものとして並べる(仮置き)


def _within(a, b, days):
    try:
        da, db = date.fromisoformat(str(a["state_date"])[:10]), date.fromisoformat(str(b["state_date"])[:10])
    except (TypeError, ValueError, KeyError):
        return False
    return abs((da - db).days) <= days


def _latest_per_source(rows):
    """同じ発信元(発行元か URL)・同じ場所・同じ区分の記録は、状態の日付がいちばん新しい 1 件だけ(同じ発信元の古い発信と新しい発信を、ばらつきにしない)。"""
    best = {}
    for r in rows:
        if not r.get("state_date"):
            continue
        k = (r.get("publisher") or r.get("url"), r.get("part") or None, r.get("source_class"))
        if k not in best or str(r["state_date"]) > str(best[k]["state_date"]):
            best[k] = r
    keep = {id(r) for r in best.values()}
    return [r for r in rows if id(r) in keep]


def spread(rows, C, unknown):
    S = C.get("spread") or {}
    days = _v(S.get("window_days"))
    groups = {}
    dated = _latest_per_source(rows)
    for i, a in enumerate(dated):
        for b in dated[i + 1:]:
            same_part = (a.get("part") or None) == (b.get("part") or None)
            whole_vs_part = bool(a.get("part")) != bool(b.get("part"))
            if not (same_part or whole_vs_part) or not _within(a, b, days) or not _differs(a, b, unknown):
                continue
            part = a.get("part") or b.get("part")
            g = groups.setdefault(part, {"part": part, "facts": [], "whole_vs_part": False})
            for x in (a, b):
                if x["fact"] not in g["facts"]:
                    g["facts"].append(x["fact"])
            g["whole_vs_part"] = g["whole_vs_part"] or whole_vs_part
    for g in groups.values():                                  # 同じ場所の利用者の記録も並べる(消さない。比べはしない)
        for r in rows:
            if r.get("source_class") == "user" and (r.get("part") or None) == g["part"] and r["fact"] not in g["facts"]:
                g.setdefault("user_facts", []).append(r["fact"])
    return list(groups.values())


# ---- 資料の項目 ----

def build_block(blocks, question, cond, now, env, c):
    """→ 資料の current_status({places: [...], line, whole_note})。聞かれた名所が無ければ places は空。"""
    from . import observations as O
    C = cfg(c)
    policy = O.load_policy()
    unknown = policy["unknown_state"]
    out = []
    for b in blocks:
        p, rows = b["place"], b["rows"]
        unseen = []
        for r in rows:
            for w in r.get("unseen") or []:
                unseen.append({"words": w, "date": r.get("state_date"), "fact": r["fact"]})
        sp = spread(rows, C, unknown) if on(c, "spread") else []
        searched = searched_for(question, p["name"], now, env, c)
        out.append({"name": p["name"], "site_ref": p["site_ref"], "candidates": [r["name"] for r in p["cands"]],
                    "current_parts": [{k: r.get(k) for k in ("part", "state", "state_date", "publisher", "source_class", "url", "fact")} for r in rows],
                    "unseen": unseen, "spread": sp,
                    "fresh": any(_fresh(r, now, policy, _subjects(cond, policy)) for r in rows),
                    "searched": searched})
    return {"places": out, "spread_line": (C.get("spread") or {}).get("line") if any(x["spread"] for x in out) else None}


def research_targets(block, cond, now, c):
    """第 4 部: 聞かれた名所に「新しい」今年の現況が 1 件も無く、まだ調べていなければ、調べる対象。"""
    if not on(c, "research"):
        return []
    R = cfg(c)["research"]
    if cond.get("route") not in (R.get("routes") or []):
        return []
    label = "・".join((R.get("subject_words") or {}).get(s, s) for s in (cond.get("subjects") or [])) or None
    out = []
    for p in block["places"]:
        if p["fresh"] or p["searched"]:
            continue
        out.append({"what": label, "where": p["name"], "why": R["why"].format(where=p["name"]), "kind": "current_status",
                    "search_words": R["search_words"].format(where=p["name"], what=label or "", year=now.year).strip(),
                    "max_searches": _v(R["max_searches_per_place"]), "max_pages": _v(R["max_pages_per_place"])})
    return out


def missing_lines(block, c):
    L = cfg(c)["lines"]
    ob = block.get("open")
    return [L["searched_none"].format(where=p["name"]) for p in block["places"] if (p.get("searched") or {}).get("found") is False] + (
        [L["searched_none"].format(where=ob["where"])] if ob and (ob.get("searched") or {}).get("found") is False else [])


# ---- 調べた印(第 4・6 部) ----

def _searched_path(env=None):
    from . import research as RS
    return RS.rdir(env) / "current_searched.jsonl"


def target_place(bid, place, env=None):
    """ask research searched --place の名前 → 調べる対象の場所の名前。資料の節「調べる」の見出しの書き方
    (「東京から行ける範囲の冬桜」= 場所 + の + 対象)でも、その対象の場所(「東京から行ける範囲」)に読み替える(2026-12-16)。
    場所の名前と同じもの・どの見出しにも当たらないものは、渡されたまま。"""
    from . import guide_brief as GB
    try:
        targets = ((GB.load(bid, env) or {}).get("research") or {}).get("targets") or []
    except (OSError, ValueError, TypeError):
        return place
    name = str(place or "").strip()
    if any(t.get("where") == name for t in targets):
        return name
    return next((t["where"] for t in targets if t.get("where") and name == f"{t['where']}の{t.get('what')}"), place)


def note_searched(bid, place, *, found, reason=None, env=None, now=None):
    from . import guide_brief as GB
    doc = GB.load(bid, env)
    place = target_place(bid, place, env)
    from . import observations as O
    now = now or O.clock_now()
    row = {"at": now.isoformat(timespec="seconds"), "brief": bid, "question": doc.get("question"), "place": place,
           "found": bool(found), **({"reason": str(reason)[:80]} if reason else {})}
    p = _searched_path(env)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8", newline="") as f:
        f.write(json.dumps(row, ensure_ascii=False) + NL)
    return row


def _searched_rows(env=None):
    try:
        return [json.loads(l) for l in _searched_path(env).read_text(encoding="utf-8").splitlines() if l.strip()]
    except (OSError, ValueError):
        return []


def searched_for(question, place, now, env=None, c=None, hours=None):
    """同じ質問・同じ名所を research.once_hours(hours を渡せばその時間)の中に調べた印(最後のもの)。→ {at, found, reason?} か None。"""
    from . import guide_brief as GB
    hours = (c or GB.cfg())["research"]["once_hours"] if hours is None else hours
    hit = None
    for r in _searched_rows(env):
        if r.get("question") != question or r.get("place") != place:
            continue
        try:
            at = datetime.fromisoformat(r["at"])
        except (KeyError, ValueError):
            continue
        if timedelta(0) <= now - at <= timedelta(hours=hours) or (at > now and (at - now) <= timedelta(hours=hours)):
            hit = {"at": r["at"], "found": r.get("found"), **({"reason": r["reason"]} if r.get("reason") else {})}
    return hit


def open_once_hours(c=None):
    """返事の反映2 の 5(本人の決定 2026-11-28「開いた質問でも毎回広く探す」): 開いた質問で「調べた印」を数える時間(時間の単位)。
    同じ答えの流れ(調べる → 記録 → 資料の作り直し)の中だけで効かせる。値は guide_mode.yaml の current_status.open.once_minutes。"""
    m = _v(open_cfg(c).get("once_minutes"))
    if m is None:
        from . import guide_brief as GB
        return (c or GB.cfg())["research"]["once_hours"]
    return float(m) / 60


def searched_recently(question, now, env=None, hours=None, c=None):
    """同じ質問を hours(既定は open_once_hours)の中に調べた印が、場所を問わず 1 つでもあるか(作り直した資料か)。"""
    hours = open_once_hours(c) if hours is None else hours
    for r in _searched_rows(env):
        if r.get("question") != question:
            continue
        try:
            at = datetime.fromisoformat(r["at"])
        except (KeyError, ValueError):
            continue
        if timedelta(0) <= now - at <= timedelta(hours=hours) or (at > now and (at - now) <= timedelta(hours=hours)):
            return True
    return False


def searched_by_brief(bid, env=None):
    return {r.get("place") for r in _searched_rows(env) if r.get("brief") == bid}


# ---- 資料の Markdown ----

def md_lines(doc, fact_md, c=None):
    C = cfg(c)
    blk = doc.get("current_status") or {}
    places = [p for p in blk.get("places") or [] if p.get("current_parts") or p.get("unseen") or p.get("searched")]
    if not places:
        return []
    S = C["section"]
    L = C["lines"]
    fx = {f["id"]: f for f in doc.get("facts") or []}
    out = [S["heading"], "", S["lead"], ""]
    for p in places:
        out.append(f"### {p['name']}")
        for r in p["current_parts"]:
            if r.get("fact") in fx:
                out.append(fact_md(fx[r["fact"]]))
        for u in p.get("unseen") or []:
            out.append(L["unseen"].format(words=u["words"], date=_jp_md(u.get("date")) or L["no_date"], fact=u["fact"]))
        for g in p.get("spread") or []:
            ids = "・".join(g["facts"] + (g.get("user_facts") or []))
            out.append(L["spread_row"].format(part=g["part"] or L["whole"], ids=ids) + (L["whole_note"] if g.get("whole_vs_part") else ""))
        s = p.get("searched")
        if s:
            out.append(L["searched_found"].format(at=s["at"][:16]) if s.get("found") else L["searched_none_md"].format(at=s["at"][:16]))
        out.append("")
    if blk.get("spread_line"):
        out += [L["spread_lead"].format(line=blk["spread_line"]), ""]
    return out


def research_step_lines(bid, c=None):
    R = cfg(c)["research"]
    return [x.format(id=bid, searches=_v(R["max_searches_per_place"]), pages=_v(R["max_pages_per_place"])) for x in R["step_lines"]]


# ---- 照合(guide_verify から) ----

def verify_cfg(c, brief):
    """利用者の記録がある資料だけ、決まった言い方(「現地で確認した記録では」)を内部の言葉の照合から外す。ほかの資料は c のまま。"""
    C = cfg(c)
    blk = brief.get("current_status")
    if not C.get("enabled") or not isinstance(blk, dict):
        return c
    if not any(r.get("source_class") == "user" for p in blk.get("places") or [] for r in p.get("current_parts") or []):
        return c
    return {**c, "internal_word_allowed_phrases": list(c.get("internal_word_allowed_phrases") or []) + list((C.get("verify") or {}).get("allowed_phrases") or [])}


def _has(words, text):
    return any(w and w in text for w in words or [])


def current_status_errors(sents, body, brief, c, env=None, err=None):
    """第 2・3・5・6 部の照合。資料に current_status があるときだけ(古い資料・切った設定では何もしない)。"""
    C = cfg(c)
    blk = brief.get("current_status")
    if not C.get("enabled") or not isinstance(blk, dict):
        return []
    V = C.get("verify") or {}
    out = []
    fx = {f["id"]: f for f in brief.get("facts") or []}
    status_words = list(c.get("state_words") or []) + list(V.get("extra_state_words") or [])
    honest = list(c.get("honest_words") or []) + list(V.get("unseen_ok_words") or [])
    for p in blk.get("places") or []:
        parts = {r["fact"]: r for r in p.get("current_parts") or []}
        part_words = sorted({r["part"] for r in parts.values() if r.get("part")}, key=len, reverse=True)
        unseen_words = [u["words"] for u in p.get("unseen") or []]
        for s in sents:
            text = s["clean"]
            cited = [parts[i] for i in s["ids"] if i in parts]
            st = _has(status_words, text)
            # 第 2 部: ある場所の記録を、別の場所・名所全体の状態として書いた文
            for r in cited:
                if r.get("part") and st and r["part"] not in text:
                    out.append(err("part_widened", s, f"{r['part']}の記録({r['fact']})を、場所を書かずに状態として書いている",
                                   f"「{r['part']}では…」と場所を書く。名所全体や別の場所の状態にしない"))
            mention = [w for w in part_words if w in text]
            if mention and st and cited and not any(r.get("part") in mention for r in cited):
                out.append(err("part_mismatch", s, f"{'・'.join(mention)}の状態の根拠が、その場所の記録ではない",
                               f"{'・'.join(mention)}の記録の印を付ける(名所全体の表示・別の場所の記録で、その場所の状態を書かない)"))
            # 第 3 部: 利用者の記録は日付と「公式ではない」を同じ文に
            for r in cited:
                if r.get("source_class") == "user":
                    md = _md(r.get("state_date"))
                    jp = _jp_md(r.get("state_date"))
                    if not ((md and md in text) or (jp and jp in text)) or not _has(V.get("user_words"), text):
                        out.append(err("user_record_unlabeled", s, f"現地で確認した記録({r['fact']})に、日付か「公式の発表ではない」ことが無い",
                                       C["lines"]["user_fix"]))
            # 第 3 部: 見ていない所
            for w in unseen_words:
                if w in text and (st or _has(V.get("unseen_state_words"), text)) and not _has(honest, text):
                    backed = any(w in (fx.get(i, {}).get("content") or "") and fx.get(i, {}).get("source_class") != "user" for i in s["ids"])
                    if not backed:
                        out.append(err("unseen_place_state", s, f"「{w}」は現地で確認していない所",
                                       f"「{w}は確認していません」と書く(別の発信元の記録があれば、その印を付けて書く)"))
        # 第 5 部: ばらつきを隠した答え
        all_ids = [i for s in sents for i in s["ids"]]
        for g in p.get("spread") or []:
            if not any(i in all_ids for i in g["facts"]):
                continue
            left = [i for i in g["facts"] if i not in all_ids]
            if left or not _has(V.get("spread_words"), body):
                out.append(err("spread_hidden", None, f"{g['part'] or C['lines']['whole']}は発信元で状態にばらつきがある({'・'.join(g['facts'])})",
                               f"「{blk.get('spread_line') or ''}」を入れ、{'・'.join(left or g['facts'])}も発信元と日付を添えて並べる"))
    out += embedded_post_quote_errors(body, brief, env, err)    # 指示書 open-question-breadth の続き 第3部
    out += earlier_errors(sents, brief, c, err)                 # 続き 第4部
    # 第 6 部: 手順を飛ばした答え
    if on(c, "steps"):
        bid = brief.get("id")
        done = searched_by_brief(bid, env) if bid else set()
        for t in (brief.get("research") or {}).get("targets") or []:
            if t.get("kind") in ("current_status", "open_breadth") and t.get("where") not in done:
                out.append(err("current_research_skipped", None, f"「{t['where']}」の今年の現況を調べる対象があるのに、調べた印が無い",
                               C["lines"]["skipped_fix"].format(id=bid, where=t["where"])))
        names = {n for p in blk.get("places") or [] for n in [p["name"], *(p.get("candidates") or [])]}
        recorded = _recorded_urls(brief, env)
        for pg in (brief.get("auto_refresh") or {}).get("pages") or []:
            if pg.get("result") == "changed" and pg.get("name") in names and pg.get("url") not in recorded:
                pl = next((p["name"] for p in blk.get("places") or [] if pg["name"] in [p["name"], *(p.get("candidates") or [])]), pg["name"])
                if pl in done:
                    continue
                out.append(err("refresh_not_recorded", None, f"「{pg['name']}」のページが読み直しで変わっているのに、記録が無い",
                               C["lines"]["refresh_fix"].format(id=bid, where=pl)))
        out += previous_refresh_errors(brief, env, c, err)     # 2026-12-03 第1部 4: 作り直す前の資料の読み直したページ
    return out


def earlier_errors(sents, brief, c, err):
    """続き 第4部 6: 少し前の様子の記録(15〜30 日前)を印にした文は、その日付と「その後の様子は確かめられていない」ことを同じ文に書く。"""
    ob = (brief.get("current_status") or {}).get("open") or {}
    ids = {k["fact"]: k for k in ob.get("earlier") or []}
    if not ids:
        return []
    E = open_cfg(c)["earlier_section"]
    out = []
    for j, s in enumerate(sents):
        nxt = sents[j + 1]["clean"] if j + 1 < len(sents) else ""      # 「…時点では見頃でした。その後の様子は確かめられていません。」の 2 文
        for i in s["ids"]:
            k = ids.get(i)
            if not k:
                continue
            md, jp = _md(k.get("state_date")), _jp_md(k.get("state_date"))
            dated = (md and md in s["clean"]) or (jp and jp in s["clean"])
            if not dated or not (_has(E["later_unknown_words"], s["clean"]) or _has(E["later_unknown_words"], nxt)):
                out.append(err("earlier_as_now", s, f"少し前の様子の記録({i}。{k.get('state_date')})を、今の様子として書いている", E["fix"]))
    return out


def embedded_post_quote_errors(body, brief, env=None, err=None):
    """公式ページに載った発行元の投稿の文を、答えに長く写した文(写しの文と max_quote_chars 字以上同じ並び)を止める。
    資料の事実の URL の記録のうち、embedded_post の写しがあるものだけを見る。"""
    from . import observations as O
    pol = O.load_policy()
    E = pol["record"].get("embedded_post") or {}
    if not E.get("enabled"):
        return []
    n = O._v(E["max_quote_chars"])
    urls = {f.get("url") for f in brief.get("facts") or [] if f.get("url")}
    if not urls:
        return []
    texts = []
    for sj in pol["subjects"]:
        for r in O.read_records(sj, env, pol, include_detail=True):
            ep = r.get("embedded_post")
            if isinstance(ep, dict) and r.get("url") in urls and ep.get("text"):
                texts.append(re.sub(r"\s+", "", ep["text"]))
    flat = re.sub(r"\s+", "", body or "")
    out = []
    for t in dict.fromkeys(texts):
        hit = next((t[i:i + n] for i in range(0, max(0, len(t) - n + 1)) if t[i:i + n] in flat), None)
        if hit:
            out.append(err("embedded_post_quoted", None, f"公式ページに載った投稿の文を写している(「{hit}…」)",
                           cfg()["post"]["quote_fix"]))
    return out


def _recorded_urls(brief, env=None):
    """資料を作った時刻より後に記録した URL(読み直したページを記録したか)。"""
    from . import observations as O
    try:
        t0 = datetime.fromisoformat(brief.get("now"))
    except (TypeError, ValueError):
        return set()
    out = set()
    pol = O.load_policy()
    for sj in pol["subjects"]:
        for r in O.read_records(sj, env, pol, include_detail=True):
            try:
                if datetime.fromisoformat(r["read_at"]) >= t0 and r.get("url"):
                    out.add(r["url"])
            except (KeyError, ValueError):
                continue
    return out


# ---- 読み直しを済ませてから答える(2026-12-03 予告が早すぎた件。指示書 night-20261203 第1部 4・5) ----
# 「作り直した資料」= 同じ質問の、この資料より前の資料が open_once_hours(調べた印を数える窓と同じ。新しい値は作らない)の中にあるもの。

def _brief_key(doc, path=None):
    try:
        t = datetime.fromisoformat(doc.get("now"))
    except (TypeError, ValueError):
        return None
    try:
        m = path.stat().st_mtime if path is not None else float("inf")
    except OSError:
        m = float("inf")
    return (t, m)


def previous_brief(brief, env=None, c=None):
    """同じ質問の、この資料の直前の資料(無ければ None)。資料の id の日付で、この資料の日と前の日の資料だけを読む。"""
    from . import guide_brief as GB
    q, bid = brief.get("question"), brief.get("id")
    d = GB.brief_dir(env)
    mine = _brief_key(brief, d / f"{bid}.json" if bid else None)
    if not q or mine is None or not d.exists():
        return None
    lo = mine[0] - timedelta(hours=open_once_hours(c))
    best = None
    for day in {mine[0].date(), (mine[0] - timedelta(days=1)).date(), lo.date()}:
        for p in d.glob(f"b{day.strftime('%Y%m%d')}-*.json"):
            if p.stem == bid:
                continue
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if doc.get("question") != q:
                continue
            k = _brief_key(doc, p)
            if k is None or not (lo <= k[0] <= mine[0]) or not k < mine:
                continue
            if best is None or k > best[0]:
                best = (k, doc)
    return best[1] if best else None


def changed_pages(doc):
    """資料の「読み直したページ」(読み直して内容が変わった公式の現況)。"""
    return [p for p in (doc.get("auto_refresh") or {}).get("pages") or [] if p.get("result") == "changed" and p.get("url")]


def previous_refresh(brief, env=None, c=None):
    """前の資料の「読み直したページ」のうち、前の資料の時刻より後に記録した URL と、記録していないページ。
    → {prev: 前の資料の id, recorded: [URL], unrecorded: [page]}(前の資料が無い・読み直したページが無いときは None)。
    記録の判定は _recorded_urls(照合の refresh_not_recorded と同じ)。記録する事実が無かったページは、今までどおり
    ask research searched --brief <前の資料かこの資料> --place <名所> --none で印を残せば数えない。"""
    prev = previous_brief(brief, env, c)
    pages = changed_pages(prev) if prev else []
    if not pages:
        return None
    rec = _recorded_urls(prev, env)
    done = searched_by_brief(prev.get("id"), env) | (searched_by_brief(brief.get("id"), env) if brief.get("id") else set())
    return {"prev": prev.get("id"),
            "recorded": [p["url"] for p in pages if p["url"] in rec],
            "unrecorded": [p for p in pages if p["url"] not in rec and p.get("name") not in done]}


def previous_refresh_errors(brief, env, c, err):
    """照合(4): 作り直した資料で答えたのに、前の資料の「読み直したページ」を記録していない。フックの無い環境でも ask verify で効く。"""
    r = previous_refresh(brief, env, c)
    if not r:
        return []
    L = cfg(c)["lines"]
    return [err("refresh_not_recorded_before_rebuild", None, L["refresh_prev_why"].format(prev=r["prev"], name=p.get("name")),
                L["refresh_prev_fix"].format(prev=r["prev"], where=p.get("name")))
            for p in r["unrecorded"]]


def rebuilt_missing(doc, env=None, c=None):
    """足りないもの(5): 前の資料で読み直して記録した URL が、作り直した資料の事実に 1 件も入っていない。→ 文(無ければ None)。"""
    r = previous_refresh(doc, env, c)
    if not r or not r["recorded"]:
        return None
    if {f.get("url") for f in doc.get("facts") or []} & set(r["recorded"]):
        return None
    from . import guide_brief as GB
    return (c or GB.cfg())["notice"]["rebuilt_missing"].format(prev=r["prev"], urls="・".join(r["recorded"]))


# ---- 開いた質問(指示書 open-question-breadth 第 1 部。2026-11-28) ----
# 場所を名指ししない質問(「週末のおすすめ」「横浜から行ける場所で紅葉」「ツバキやサザンカが見られるところ」)でも、
# 1. 手元の今年の現況(日付つき)を聞かれた対象で全部集めて資料に並べ(候補に無ければ候補に足す)、
# 2. 広く探す対象(research.targets の kind: open_breadth)を 1 つ出す。調べた印は名指しの質問と同じ ask research searched(--place は対象の where)。
# 照合の「調べる手順を飛ばした答え」(current_research_skipped)も同じ決まりで見る。値は guide_mode.yaml の current_status.open。

def open_cfg(c=None):
    return cfg(c).get("open") or {}


def is_open(question, cond, asked, towns=(), c=None):
    """開いた質問か: 設定が有効・経路が open.routes・聞かれた名所(asked_places)が無い・市区町村を挙げていない。"""
    OC = open_cfg(c)
    if not on(c) or not OC.get("enabled"):
        return False
    if cond.get("route") not in (OC.get("routes") or []):
        return False
    return not asked and not towns


def _open_species(question):
    """聞かれた種(種の表で引けるもの)→ (表示の名前の一覧, 記録の文と照らす語の一覧)。"""
    from . import season_place as SP
    try:
        sps = SP.resolve_all(question)
    except (KeyError, TypeError, ValueError):
        sps = []
    names, words = [], []
    for sp in sps:
        if sp.get("name") and sp["name"] not in names:
            names.append(sp["name"])
        for w in [sp.get("name"), *(sp.get("match") or []), *(sp.get("words") or [])]:
            if w and w not in words:
                words.append(w)
    return names, words


def _open_where(cond, c):
    L = open_cfg(c)["lines"]
    if cond.get("area_names"):
        return "・".join(cond["area_names"])
    if cond.get("region"):
        return str(cond["region"])
    if cond.get("origin"):
        return L["where_origin"].format(origin=cond["origin"])
    return L["where_default"]


def _open_what(cond, species, c):
    if species:
        return "・".join(species)
    sw = (cfg(c)["research"].get("subject_words") or {})
    return "・".join(sw.get(s, s) for s in (cond.get("subjects") or [])) or None


def _record_name(r, cands, policy):
    from . import observations as O
    hit = O.match_record(r, cands or [], policy)
    if hit:
        return hit["name"], hit.get("prefecture"), hit.get("city")
    return r.get("name"), r.get("prefecture"), r.get("city")


def event_only(state, c=None):
    """指示書 open-question-breadth の続き 第6部(本人の返事 9): 状態の文が行事の語(research.event_period_re と同じ語)だけで、
    花や色づきの状態の語(open.event_only.state_words)が無いか(「コスモスまつり終了について」)。"""
    from . import research as RS
    st = state or ""
    ev = RS.cfg()["event_period_re"]
    if not re.search(ev, st):
        return False
    rest = re.sub(r"[^\s、。・,()()「」]*(?:%s)" % ev, "", st)
    return not any(w in rest for w in open_cfg(c)["event_only"]["state_words"])


def open_records(question, cond, now, env=None, c=None, species_words=None, older=False):
    """手元の今年の現況(日付つき・状態あり・行事でない)を、聞かれた対象(種を挙げたらその種の語が記録にあるもの)で集める。
    名所・発信元ごとに、いちばん新しい状態の日付の記録 1 件。状態の日付が open.recent_days より古いものは入れない。新しい順。
    older=True(続き 第4部): open.recent_days より古く open.earlier_days 以内の記録(「少し前の様子」)。"""
    from . import observations as O
    OC = open_cfg(c)
    policy = O.load_policy()
    days = _v(OC["recent_days"])
    lo = days + 1 if older else 0
    if older:
        days = _v(OC["earlier_days"])
    words = species_words or []
    out = []
    for sj in _subjects(cond, policy):
        cands = O.all_candidates(sj, policy)
        flower_names = {k for x in cands for k in x.get("flower_kinds") or []} if sj == "flowers" else set()
        for r in O.read_records(sj, env, policy, include_detail=True):   # part のある記録(三溪園の土橋のモミジ など)も。利用者の記録は入れない
            sd = O.state_date_of(r)
            if not r.get("state") or r.get("event") or not sd or not _this_year(r, now) or r.get("source_class") == "user":
                continue
            if _host_class(r) != "official":                  # 公式ページで確かめた記録だけ(紹介サイトの状態は、開いた質問の手元の現況にしない)
                continue
            try:
                age = (now.date() - date.fromisoformat(str(sd)[:10])).days
            except ValueError:
                continue
            if age < lo or age > days:
                continue
            if event_only(r.get("state"), c):                 # 続き 第6部: 行事の終了だけの記録は、手元の現況の節に入れない(記録は消さない)
                continue
            text = " ".join(str(r.get(k) or "") for k in ("state", "kind", "name"))
            if sj == "flowers" and r.get("part"):            # 本人の決定(2026-11-28): 場所を分けた記録は、その記録の花としてだけ(「コスモス園」の皇帝ダリアはコスモスではない)
                text = O.part_kind(r, [], flower_names) or text
            if words and not any(_sp_word_in(w, text) for w in words):   # 2026-12-16: 仲間の語(カモ)は前後がカタカナでないときだけ
                continue
            name, pref, city = _record_name(r, cands, policy)
            if not name:
                continue
            out.append({**r, "subject": r.get("subject") or sj, "_name": name, "_pref": pref, "_city": city, "_sd": str(sd)[:10]})
    out.sort(key=lambda r: (r["_sd"], r.get("read_at") or ""), reverse=True)
    seen, rows = set(), []
    for r in out:
        k = (O._key(r["_name"]), r.get("part") or None, r.get("publisher") or r.get("url"), r["subject"])
        if k in seen:
            continue
        seen.add(k)
        rows.append(r)
    return rows


def _host_class(r):
    """資料の事実と同じ区分(URL のホストで決める。guide_brief._source_class)。"""
    from . import guide_brief as GB
    return GB._source_class(r.get("url"), r.get("source_class"))


def _legend_state(r, policy):
    """凡例のある発行元の記号(日光市観光協会の ▼・◎ など)は、凡例の語を添える(「▼(凡例: 見頃過ぎ)」)。記号でなければ原文のまま。"""
    st = (r.get("state") or "").strip()
    legend = next((m for p, m in ((policy.get("state_symbols") or {}).get("by_publisher") or {}).items() if p in (r.get("publisher") or "")), None)
    if legend and st and st[0] in legend:
        return f"{st}(凡例: {legend[st[0]]})"
    return st


def _pref_of(r):
    from . import observations as O
    return r.get("_pref") or (O.prefecture_of_city(r["_city"]) if r.get("_city") else None)


def _one_per_place(recs, subjects):
    """決めた対象の記録を、場所ごとに 1 件にする(並びは変えない)。一部(part)だけの記録は候補の場所にならないので、場所全体の記録を先に選ぶ。"""
    from . import observations as O
    if not subjects:
        return recs
    best = {}
    for i, r in enumerate(recs):
        k = (r.get("subject"), O._key(r.get("_name")))
        if k[0] in subjects and (k not in best or (recs[best[k]].get("part") and not r.get("part"))):
            best[k] = i
    keep = set(best.values())
    return [r for i, r in enumerate(recs) if r.get("subject") not in subjects or i in keep]


def capped_records(recs, OC):
    """手元の今年の現況の記録(新しい順)を上限で切る(2026-12-07 夜の自動運転 第7部 7-1)。
    まず対象(紅葉・花・野鳥)ごとに max_known_by_subject の件数まで新しい順に取り、残りの枠(全体の上限 max_known まで)を
    新しい順に埋める。対象が 1 つだけの質問は、今までどおり全体の上限まで入る。並びは元の新しい順のまま。
    one_per_place の対象(花)は、1 つの場所は 1 件まで(本人の決定 2026-12-26)。場所全体の記録を先に、無ければいちばん新しい一部の記録。"""
    recs = _one_per_place(recs, _v(OC.get("one_per_place")) or [])
    total = _v(OC["max_known"])
    share = _v(OC.get("max_known_by_subject")) or {}
    spread = _v(OC.get("spread_prefectures")) or []
    take, n = set(), {}
    seen = set()

    def near(i):
        from . import guide_brief as GB
        r = recs[i]
        zero = bool(OC.get("spread_last_re") and re.search(OC["spread_last_re"], r.get("state") or ""))
        pref = _pref_of(r)
        groups = GB.cfg().get("region_groups") or []
        return zero, next((k for k, g in enumerate(groups) if pref in g["prefectures"]), len(groups)), i
    for i in sorted(range(len(recs)), key=near) if spread else []:   # 2026-12-25: 決めた対象(野鳥)は、先に都県ごとに 1 件(1 つの県の記録で枠が埋まらないように)。近い地域から
        r = recs[i]
        sj = r.get("subject")
        k = (sj, _pref_of(r)) if sj in spread else None
        if k and k[1] and k not in seen and len(take) < total and n.get(sj, 0) < int(share.get(sj, 0)):
            seen.add(k)
            take.add(i)
            n[sj] = n.get(sj, 0) + 1
    for i, r in enumerate(recs):
        sj = r.get("subject")
        if i in take:
            continue
        if len(take) < total and n.get(sj, 0) < int(share.get(sj, 0)):
            take.add(i)
            n[sj] = n.get(sj, 0) + 1
    for i, r in enumerate(recs):
        if len(take) >= total:
            break
        take.add(i)
    return [r for i, r in enumerate(recs) if i in take]


def add_open_facts(F, question, cond, cands, now, env, c, only=None, grow=True):
    """手元の今年の現況を事実にし(同じ名所・同じ URL・同じ日付の事実が既にあれば指すだけ)、候補に無い名所は候補に足す。
    → {where, what, species, known: [{name, fact, state_date, publisher, source_class}]}(新しい順)。
    only: 記録を絞る条件(記録 → 真偽)。grow=False: 候補を足さず、候補の中身も変えない(add_candidate_facts)。"""
    from . import observations as O
    OC = open_cfg(c)
    species, words = _open_species(question)
    recs = open_records(question, cond, now, env, c, species_words=words if species else None)
    if only is not None:
        recs = [r for r in recs if only(r)]
    from . import year_end_open as YE
    ck = YE.of(F, cond, now, env, c)                       # 2026-12-26: 年末年始で対象の日が全部休みの場所(と、園の休みの一部)の記録は使わない(件数の枠も使わない)
    if not grow:
        OC = {**OC, "one_per_place": None}                 # 候補の名所の現況を足すだけの経路は、今までどおり
    if ck is not None:
        picked = {id(r) for r in capped_records(recs, OC)}      # 休みでなければ資料に載っていた記録(「注意」に書くかの判断)
        recs = [r for r in recs if not ck.closed_record(r, picked=id(r) in picked)]
    known = []
    by_name = {O._key(n): r for r in cands for n in [r.get("name"), *(r.get("merged_from") or [])] if n}
    policy = O.load_policy()
    for r in capped_records(recs, OC):                     # 2026-12-07 夜: 上限を対象ごとに分ける(紅葉の記録で野鳥が押し出されないように)
        name = r["_name"]
        if not r.get("_pref") and r.get("_city"):
            r["_pref"] = O.prefecture_of_city(r["_city"])   # 第8部の続き(2026-12-04): 市町村だけの記録(本埜白鳥の郷・印西市)も都県で数える
        have = next((f for f in F.rows if f.get("kind") == "current" and O._key(f.get("place")) == O._key(name)
                     and (f.get("url") or None) == (r.get("url") or None) and (f.get("observed") or None) == r["_sd"]
                     and (r.get("state") or "") in (f.get("content") or "")), None)   # 状態の文も同じときだけ指す(同じ日に読み直した別の文を隠さない)
        label = name + (f"({r['part']})" if r.get("part") else "")
        fr = have or F.add("current", OC["lines"]["dated"].format(name=label, state=_flower_state(r, _legend_state(r, policy)) + post_mark(r, c), md=_md(r["_sd"]), publisher=r.get("publisher") or ""), place=name, source=r.get("publisher"), url=r.get("url"),
                           source_class=r.get("source_class"), observed=r["_sd"], read_at=r.get("read_at"),
                           extra={"state": r.get("state"), "state_norm": r.get("state_norm"), "part": r.get("part"), "_pref": r.get("_pref"), "_city": r.get("_city"),
                                  "freshness": O.freshness(r, now.date(), r["subject"], policy)["label"]})
        if fr is None:
            continue
        fr.setdefault("subject", r["subject"])               # 2026-12-26: ページの段が、同じ場所の別の対象の記録と混ぜないため
        if r.get("kind"):
            fr.setdefault("record_kind", r["kind"])
        if grow and r.get("typical") and r["subject"] == "flowers":     # 2026-12-26(本人の指示): 同じ記事に例年の見ごろが書いてあれば、見ごろの前かどうかを書けるように事実にする
            F.add("typical", OC["lines"]["typical"].format(name=name, typical=r["typical"], publisher=r.get("publisher") or ""), place=name, source=r.get("publisher"),
                  url=r.get("url"), source_class=r.get("source_class"), extra={"_pref": r.get("_pref"), "_city": r.get("_city")})
        cand = by_name.get(O._key(name))
        if not grow:
            pass                                          # 候補の名所の現況を事実にするだけ(候補・順位は計画のまま)
        elif cand is None and r.get("part"):
            pass                                          # part のある記録だけの名所は、候補にしない(順位・候補の今年の現況に part の記録を使わない。指示書 current-status 第 2 部)
        elif cand is None:
            cand = {"subject": r["subject"], "rank": None, "name": name, "chosen": False, "basis": "current",
                    "current_state": r.get("state_norm") or r.get("state"), "current_date": r["_sd"], "prefecture": r.get("_pref"), "city": r.get("_city"),
                    "group": group_of(r.get("_pref")), "reasons": [OC["lines"]["candidate_reason"]]}
            cands.append(cand)
            by_name[O._key(name)] = cand
        elif not cand.get("current_state") and not r.get("part"):
            cand["current_state"] = r.get("state_norm") or r.get("state")
            cand["basis"] = "current"
        known.append({"name": name, "fact": fr["id"], "state_date": r["_sd"], "publisher": fr.get("source"), "source_class": fr.get("source_class"),
                      "prefecture": r.get("_pref") or (cand or {}).get("prefecture")})   # 第8部: 手元の現況のある都県
    earlier = []                                           # 続き 第4部: 少し前の様子(同じ場所に 14 日以内の記録があれば出さない。候補・順位には使わない)
    newer_on_page = {(O._key(r["_name"]), r.get("url")) for r in recs}   # 2026-12-25: 上限で切った記録と同じページの古い記録(12/16 の 278 羽があるのに 12/6 の 200 羽)は出さない
    recent_names = {O._key(k["name"]) for k in known}      # 2026-12-07 夜: 実際に入れた分だけを除く(上限で切った記録の名所は、少し前の様子に出てよい)
    for r in open_records(question, cond, now, env, c, species_words=words if species else None, older=True):
        if only is not None and not only(r):
            continue
        if ck is not None and ck.closed_record(r):
            continue
        if (O._key(r["_name"]), r.get("url")) in newer_on_page:
            continue
        if O._key(r["_name"]) in recent_names or len(earlier) >= _v(OC["max_known"]):
            continue
        label = r["_name"] + (f"({r['part']})" if r.get("part") else "")
        fr = F.add("current", OC["lines"]["earlier"].format(name=label, state=_flower_state(r, _legend_state(r, policy)) + post_mark(r, c), md=_md(r["_sd"]), publisher=r.get("publisher") or ""),
                   place=r["_name"], source=r.get("publisher"), url=r.get("url"), source_class=r.get("source_class"), observed=r["_sd"], read_at=r.get("read_at"),
                   extra={"state": r.get("state"), "state_norm": r.get("state_norm"), "part": r.get("part"), "earlier": True, "_pref": r.get("_pref"), "_city": r.get("_city")})
        if fr is None:
            continue
        fr.setdefault("subject", r["subject"])
        if r.get("kind"):
            fr.setdefault("record_kind", r["kind"])
        recent_names.add(O._key(r["_name"]))
        earlier.append({"name": r["_name"], "fact": fr["id"], "state_date": r["_sd"], "publisher": fr.get("source")})
    return {"where": _open_where(cond, c), "what": _open_what(cond, species, c), "species": species, "known": known, "earlier": earlier}


def candidate_routes(c=None):
    """候補の名所の手元の現況を事実にする経路(guide_mode.yaml の current_status.candidate_current.routes)。"""
    C = cfg(c).get("candidate_current") or {}
    return list(C.get("routes") or []) if C.get("enabled") else []


def add_candidate_facts(F, question, cond, cands, now, env, c):
    """日付つきの種の質問(species_dated など。開いた質問の経路の外)で、資料の候補に入っている名所の、
    聞かれた対象(cond.subjects)の手元の今年の現況を事実にする。候補は足さず、候補の中身も変えない。
    新しさ・書き方の決まりは開いた質問と同じ(open_records・add_open_facts)。対象が決まっていない質問では何もしない。"""
    from . import observations as O
    subjects = set(cond.get("subjects") or [])
    if not subjects or cond.get("route") not in candidate_routes(c):
        return None
    names = {O._key(n) for r in cands for n in [r.get("name"), *(r.get("merged_from") or [])] if n}
    names.discard("")
    if not names:
        return None

    def only(r):
        return r.get("subject") in subjects and O._key(r.get("_name")) in names

    return add_open_facts(F, question, cond, cands, now, env, c, only=only, grow=False)


def open_targets(block, question, now, env=None, c=None):
    """広く探す対象(1 つ)。同じ質問・同じ where で research.once_hours の中に調べた印があれば出さない。"""
    if not block or not on(c, "research"):
        return []
    OC = open_cfg(c)
    where = block["where"]
    if block.get("searched"):
        return []
    what = block.get("what") or ""
    return [{"what": what or None, "where": where, "why": OC["why"].format(where=where, what=what), "kind": "open_breadth",
             "search_words": OC["search_words"].format(where=where, what=what, year=now.year, month=now.month).strip(),
             "known": [k["name"] for k in block.get("known") or []],
             "max_searches": _v(OC["max_searches"]), "max_pages": _v(OC["max_pages"]),
             "blocked_domains": open_blocked_domains(), **open_spread(block, c)}]


def open_spread(block, c=None):
    """指示書 weekend-page-sections 第8部(2026-12-04): 広く探す目安を、手元の現況のある都県の外で数えるための材料。
    → {known_prefectures: [手元の今年の現況のある都県], todo_groups: [範囲の地域の組のうち、手元の現況が 1 つも無い組の名前]}"""
    from . import guide_brief as GB
    from . import coverage as CV
    known = []
    for k in block.get("known") or []:
        p = k.get("prefecture")
        if p and p not in known:
            known.append(p)
    try:
        in_range = {p for p, _km in CV.range_prefectures()}
    except (OSError, KeyError, TypeError, ValueError):
        in_range = set()
    todo = [g["name"] for g in GB.cfg().get("region_groups") or []
            if any(p in in_range for p in g["prefectures"]) and not any(p in known for p in g["prefectures"])]
    return {"known_prefectures": known, "todo_groups": todo}


def group_of(pref):
    """都県 → 地域の組の名前(guide_mode.yaml の region_groups)。無ければ None。"""
    from . import guide_brief as GB
    return next((g["name"] for g in GB.cfg().get("region_groups") or [] if pref and pref in g["prefectures"]), None)


def open_breadth_unspread(bid, place, env=None, c=None):
    """第8部: 開いた質問の「広く探す」に調べた印を付けてよいか。資料(bid)の広く探す対象(where が place)があり、
    資料を作ったあとに記録した今年の現況・未確認の場所(ask record・ask record-unverified)に、手元の都県の外のものが 1 つも無ければ、
    止める理由の文(エージェント向け)。そうでなければ None。"""
    from . import guide_brief as GB
    from .paths import data_path
    try:
        brief = GB.load(bid, env) or {}
    except (OSError, ValueError, TypeError):
        return None
    t = next((x for x in (brief.get("research") or {}).get("targets") or [] if x.get("kind") == "open_breadth" and x.get("where") == place), None)
    if not t:
        return None
    try:
        since = datetime.fromisoformat(brief["now"])
    except (KeyError, ValueError, TypeError):
        return None
    known = set(t.get("known_prefectures") or [])
    seen = set()
    rows = []
    for f in sorted(data_path("observations", env).glob("*.jsonl")):
        if "." in f.stem:                                  # 控え(flowers.before-stage83.jsonl など)は見ない
            continue
        rows += [(r, r.get("read_at")) for r in _jsonl(f)]
    rows += [(r, r.get("recorded_at")) for r in _jsonl(data_path("unverified/spots.jsonl", env))]
    for r, at in rows:
        try:
            if not at or datetime.fromisoformat(at) < since:
                continue
        except ValueError:
            continue
        if r.get("prefecture") and r["prefecture"] not in known:
            seen.add(r["prefecture"])
    if seen:
        return None
    OC = open_cfg(c)
    return OC["spread_stop"].format(known="・".join(sorted(known)) or "-", todo="・".join(t.get("todo_groups") or []) or "-")


def _jsonl(p):
    out = []
    try:
        with open(p, encoding="utf-8") as fh:
            for ln in fh:
                ln = ln.strip()
                if ln:
                    try:
                        out.append(json.loads(ln))
                    except ValueError:
                        continue
    except OSError:
        pass
    return out


def open_blocked_domains():
    """検索から外すドメイン(使わない出典: 予想・転載のホスト、読まないホスト、不採用のホスト、使い方を限るホスト)。"""
    from . import observations as O
    from . import publisher as P
    rec = O.load_policy().get("record") or {}
    out = list((P.cfg().get("unused_sources") or {}).get("unused") or [])
    out += list(_v(rec.get("not_read_hosts") or {"value": []}) or [])
    out += list(rec.get("rejected_hosts") or [])
    out += list(_v((rec.get("restricted_sources") or {}).get("hosts") or {"value": []}) or [])
    return sorted(dict.fromkeys(h for h in out if h))


def open_md_lines(doc, fact_md, c=None):
    blk = (doc.get("current_status") or {}).get("open")
    if not blk:
        return []
    S = open_cfg(c)["section"]
    fx = {f["id"]: f for f in doc.get("facts") or []}
    out = [S["heading"], "", S["lead"].format(where=blk["where"], what=blk.get("what") or ""), ""]
    rows = [fact_md(fx[k["fact"]]) for k in blk.get("known") or [] if k.get("fact") in fx]
    out += rows or [S["none"]]
    s = blk.get("searched")
    if s:
        L = cfg(c)["lines"]
        out.append(L["searched_found"].format(at=s["at"][:16]) if s.get("found") else L["searched_none_md"].format(at=s["at"][:16]))
    out.append("")
    er = [fact_md(fx[k["fact"]]) for k in blk.get("earlier") or [] if k.get("fact") in fx]
    if er:                                                 # 続き 第4部: 少し前の様子(並べる順は 今年の現況 → 少し前の様子 → 例年の目安 → 未確認)
        E = open_cfg(c)["earlier_section"]
        out += [E["heading"], "", E["lead"], ""] + er + [""]
    return out


def open_step_lines(bid, target, c=None):
    OC = open_cfg(c)
    return [x.format(id=bid, where=target["where"], searches=target["max_searches"], pages=target["max_pages"], target=_v(OC["target_confirmed"]),
                     blocked="・".join(target.get("blocked_domains") or []),
                     known="・".join(target.get("known_prefectures") or []) or "なし",
                     todo="・".join(target.get("todo_groups") or []) or "なし") for x in OC["step_lines"]]


def _sp_word_in(w, text):
    """仲間の語(カモ)は前後がカタカナでないときだけ当てる(season_place.word_in)。"""
    from . import season_place as SP
    return SP.word_in(w, text)
