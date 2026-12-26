"""開いた質問(「今週末のおすすめは?」)に、その日に開かれる観察会を「参加できるイベント」として足す(本人の決定 2026-12-23)。

- 行事の台帳(facility_events)の承認済みの施設のものだけ。申し込みの締め切りを過ぎたものは出さない。満員かどうかは分からないので、公式ページで確かめる文を添える。
- 位置は施設のある市区町村の代表点(data/guide/places.yaml)。無ければ地図に出さない。
- 数・語・文は data/ask/guide_mode.yaml の event_picks。通信しない。"""
from datetime import date


def cfg(c=None):
    if c is None:
        from . import guide_brief as GB
        c = GB.cfg()
    return c.get("event_picks") or {}


def applies(question, cond, c=None):
    C = cfg(c)
    return bool(C.get("enabled")) and cond.get("route") in C["routes"] and is_open(question, cond)


def is_open(question, cond):
    """場所・地域・種・対象(花・紅葉・野鳥・氷の花)を決めない質問か。"""
    from . import ask
    from . import chance as CH
    from . import guide_materials as GM
    subs = set(cond.get("subjects") or [])
    if (subs and subs != set(ask.load_policy()["default_subjects"])) or CH.named(question):
        return False
    return not (cond.get("region") or cond.get("area_names") or GM.question_towns(question) or GM.species_match_words(question))


def _days(e):
    return date.fromisoformat(e.get("date") or e["start"]), date.fromisoformat(e.get("date") or e["end"])


def select(cond, today, C, doc=None):
    """→ [{facility(施設の行), events(同じ名前の、対象の日の行事)}] を max_items 件まで。申し込みの要らないものを先に、施設が重ならないように。"""
    from . import event_index as EI
    doc = doc if doc is not None else EI.build(today)
    facs = {f["id"]: f for f in doc.get("facilities") or []}
    days = [(date.fromisoformat(p[0][:10]), date.fromisoformat(p[-1][:10])) for p in cond.get("periods") or [] if p]
    groups = {}
    for e in doc.get("events") or []:
        if e.get("kind") not in C["kinds"] or e.get("facility") not in facs:
            continue
        a, b = _days(e)
        if b < today or not any(a <= t and b >= s for s, t in days):
            continue
        if e.get("deadline") and date.fromisoformat(e["deadline"]) < today:
            continue
        groups.setdefault((e["facility"], e["title"]), []).append(e)
    rows = [{"facility": facs[k[0]], "events": sorted(v, key=lambda e: _days(e)[0])} for k, v in groups.items()]
    rows.sort(key=lambda r: (C["signup_order"].index(r["events"][0].get("signup") or "unknown"), _days(r["events"][0])[0], r["facility"]["id"], r["events"][0]["title"]))
    out, seen = [], set()
    for r in rows:
        if r["facility"]["id"] not in seen and len(out) < C["max_items"]["value"]:
            seen.add(r["facility"]["id"])
            out.append(r)
    return out


def _when(events, pol):
    from . import facility_events as FE
    out = []
    for e in events:
        a, b = _days(e)
        out.append(f"{FE._md_ja(a.isoformat())}({FE._wd(a.isoformat(), pol)})" + ("" if a == b else f"〜{FE._md_ja(b.isoformat())}({FE._wd(b.isoformat(), pol)})"))
    return "・".join(out)


def add(F, question, cond, now, c, doc=None):
    """資料の事実に足す。→ 資料の event_picks の一覧(無ければ [])。"""
    from . import facility_events as FE
    from . import guide
    C = cfg(c)
    if not applies(question, cond, c):
        return []
    today = now.date() if hasattr(now, "date") else now
    pol = FE.policy()
    out = []
    for r in select(cond, today, C, doc):
        fac, e = r["facility"], r["events"][0]
        when = _when(r["events"], pol) + (" " + e["time"] if e.get("time") else "")
        signup = C["signup"][e.get("signup") or "unknown"]
        f = F.add("event", C["line"].format(facility=fac["name"], kind=e["kind"], title=e["title"], when=when, target=C["target"].format(target=e["target"]) if e.get("target") else "",
                                            signup=signup), place=fac["name"], source=fac["name"], url=e["url"], source_class="official",
                  extra={"_pref": fac.get("prefecture"), "_city": fac.get("city")})
        if f is None:
            continue
        pt = guide.load_places().get((fac.get("prefecture"), fac.get("city"))) or {}
        out.append({"title": e["title"], "facility": fac["name"], "facility_id": fac["id"], "prefecture": fac.get("prefecture"), "city": fac.get("city"),
                    "dates": [[d.isoformat() for d in _days(x)] for x in r["events"]], "time": e.get("time"), "when": when,
                    "signup": e.get("signup") or "unknown", "signup_text": signup, "url": e["url"], "lat": pt.get("lat"), "lon": pt.get("lon"),
                    "coord_source": "municipality" if pt else None, "fact": f["id"]})
    return out


def md_lines(doc, c=None):
    rows = doc.get("event_picks") or []
    if not rows:
        return []
    S = cfg(c)["section"]
    return [S["heading"], "", S["lead"], ""] + [S["row"].format(**r) for r in rows] + [""]


def errors(body, brief, c=None):
    """照合: 参加できるイベントが資料にあるのに、答えに 1 つも無い。"""
    rows = brief.get("event_picks") or []
    if not rows or any(r["title"] in body for r in rows):
        return []
    K = cfg(c)["check"]
    return [{"code": "event_pick_missing", "line": 0, "sentence": "", "detail": K["why"], "fix": K["fix"].format(facts="・".join(r["fact"] for r in rows))}]


def in_answer(r, rows, text):
    """答えの文に、この行事が書いてあるか。同じ名前の行事がほかの施設にもあるときは、施設の名前も同じ行に要る。"""
    same = any(x is not r and x["title"] == r["title"] for x in rows)
    return any(r["title"] in line and (not same or r["facility"] in line) for line in (text or "").splitlines())


def marks(brief, text=None):
    """レーダーのマーク(radar.build の places の形)。text(答えの文)を渡すと、答えに書いた行事だけ(2026-12-26)。"""
    rows = brief.get("event_picks") or []
    return [{"name": r["title"], "subject": "events", "tier": "this_year", "lat": r.get("lat"), "lon": r.get("lon"), "key": key(r),
             "state": f"{r['facility']} {r['when']}。{r['signup_text']}", "species": ""} for r in rows if text is None or in_answer(r, rows, text)]


def key(r):
    return f"event:{r['facility_id']}:{r['title']}"


def radar_sources(brief):
    """レーダーのマークの文の数字の出どころ → {key: [文]}(radar.check の C)。"""
    fx = {f["id"]: f for f in brief.get("facts") or []}
    return {key(r): [r["title"], (fx.get(r["fact"]) or {}).get("content") or ""] for r in brief.get("event_picks") or []}
