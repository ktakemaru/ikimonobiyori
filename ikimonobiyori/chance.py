"""条件がそろった日だけ見られる自然現象(氷の花など)を、時期の中のおすすめに出す(本人の依頼 2026-12-23)。

- 対象の日が例年の時期に入る名所と、最近の公式の記録がある名所を、条件の注意つきで資料の候補と事実に入れる。
- 気温の予報は使わない(当日に見られるかは判定しない)。注意の文を必ず添える。
- 場所・時期・注意の文・語は data/ask/guide_mode.yaml の conditional_phenomena。通信しない。"""


def cfg(c=None):
    if c is None:
        from . import guide_brief as GB
        c = GB.cfg()
    return c.get("conditional_phenomena") or {}


def named(question, c=None):
    """質問が名前を挙げた現象(設定の行)の一覧。"""
    C = cfg(c)
    if not C.get("enabled"):
        return []
    return [x for x in C.get("items") or [] if any(w in (question or "") for w in x["words"])]


def _applies(item, question, cond, c):
    """場所や種を決めない質問か、その現象の名前を挙げた質問だけ。地域・市区町村を決めた質問、別の種の質問では出さない。"""
    from . import guide_materials as GM
    if item["subject"] not in (cond.get("subjects") or []):
        return False
    if cond.get("route") not in cfg(c)["routes"]:
        return False
    if any(w in question for w in item["words"]):
        return True
    return not (cond.get("region") or cond.get("area_names") or GM.question_towns(question) or GM.species_match_words(question))


def add(F, question, cond, cands, now, env, c):
    """資料の事実と候補に足す。→ [{name, words, note, note_words, facts: [id], places: [名前]}](出すものが無ければ [])。"""
    from . import current_status as CS
    from . import guide_brief as GB
    from . import observations as O
    from . import page_tiers as PT
    from . import year_end_open as YE
    C = cfg(c)
    out = []
    if not C.get("enabled"):
        return out
    ck = YE.of(F, cond, now, env, c)                       # 2026-12-26: 年末年始で休みの場所を、おすすめに入れるように書かない
    P, doc = PT.policy(c), {"dates": {"periods": cond.get("periods") or [], "today": now.date().isoformat()}}
    day, last = PT.first_day(doc), PT.last_day(doc)

    def is_closed(name, pref):                             # 2026-12-27(1-4-3): 年末年始の外でも、公式の休園日の決まりで対象の日が全部休みの場所は、名前を出さない
        if ck is not None and ck.status(name, pref)["status"] == "closed":
            return True
        return PT.closed_days({"name": name, "prefecture": pref}, F.rows, day, last, P) is not None

    mds = [x[5:10] for ds in cond.get("periods") or [] for x in ds] or [now.strftime("%m-%d")]
    for item in C.get("items") or []:
        if not _applies(item, question, cond, c):
            continue
        typical = [p for p in item["places"] if GB._covers(p["window"], mds)]
        if not typical:
            continue                                       # どの名所も例年の時期の外
        facts, places = [], []

        def push(name, pref, city, fact, **row):
            if fact is None:
                return
            closed = is_closed(name, pref)                 # 候補には残す(段の側で「注意」に書く)
            if not closed:
                facts.append(fact["id"])
                if name in places:
                    return
                places.append(name)
            cands.append({"subject": item["subject"], "rank": None, "name": name, "chosen": False, "prefecture": pref, "city": city,
                          "group": GB._group_of(pref, c), "phenomenon": item["name"], "reasons": [C["label"].format(name=item["name"])], **row})

        L = C["lines"]
        for r in CS.open_records(question, {**cond, "subjects": [item["subject"]]}, now, env, c, species_words=item["words"]):
            if ck is not None and ck.closed_record(r, picked=True):
                continue
            label = r["_name"] + (f"({r['part']})" if r.get("part") else "")
            f = F.add("current", CS.open_cfg(c)["lines"]["dated"].format(name=label, state=CS._flower_state(r, r["state"]), md=CS._md(r["_sd"]), publisher=r.get("publisher") or ""),
                      place=r["_name"], source=r.get("publisher"), url=r.get("url"), source_class=r.get("source_class"), observed=r["_sd"], read_at=r.get("read_at"),
                      extra={"state": r.get("state"), "state_norm": r.get("state_norm"), "part": r.get("part"), "_pref": r.get("_pref"), "_city": r.get("_city"),
                             "freshness": O.freshness(r, now.date(), r["subject"], O.load_policy())["label"]})
            push(r["_name"], r.get("_pref"), r.get("_city"), f, basis="current", current_state=C["seen_state"].format(name=item["name"]), current_date=r["_sd"])
        for p in typical:
            f = F.add("typical", L["typical"].format(place=p["name"], name=item["name"], text=p["text"], note=item["note"]), place=p["name"],
                      source=p["publisher"], url=p["url"], source_class="official", extra={"_pref": p["prefecture"], "_city": p["city"]})
            push(p["name"], p["prefecture"], p["city"], f, basis="typical", outlook=C["in_season_outlook"])
        if facts:
            out.append({"name": item["name"], "words": item["words"], "note": item["note"], "note_words": item["note_words"], "facts": facts, "places": places})
    return out


def md_lines(doc, c=None):
    C = cfg(c)
    blk = doc.get("conditional_phenomena") or []
    if not blk:
        return []
    out = [C["section"]["heading"], "", C["section"]["lead"], ""]
    for b in blk:
        out.append(C["section"]["row"].format(name=b["name"], places="・".join(b["places"]), facts="・".join(b["facts"]), note=b["note"]))
    return out + [""]


def errors(body, brief, c=None):
    """照合: 時期の中の現象が答えに無い・注意の語が無い。資料に節が無ければ何もしない。"""
    C = cfg(c)
    out = []
    for b in brief.get("conditional_phenomena") or []:
        v = {"name": b["name"], "facts": "・".join(b["facts"]), "note": b["note"]}
        code = "chance_missing" if not any(w in body for w in b["words"]) else None if any(w in body for w in b["note_words"]) else "chance_note_missing"
        if code:
            out.append({"code": code, "line": 0, "sentence": "", "detail": C["check"][code]["why"].format(**v), "fix": C["check"][code]["fix"].format(**v)})
    return out
