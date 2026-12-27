"""おすすめページの段(指示書 biyori-page-unify-instructions-20261219 の 2-2・2-4)。

資料(ask brief)の候補ごとに、ページのどの段に置くかを 1 回だけ決めて資料に書く(ページ・イキモノレーダー・コンシェルは同じ値を読む)。
- this_year(上の段「今年の裏づけがある場所」): 今年の現況があり、その日付が対象の最初の日から stale_days 日より新しく、見頃を過ぎていない場所。
- typical(下の段「例年の見頃にあたる場所」): 今年の裏づけは無い(または古い・様子が分からない)が、例年の見込みが見頃の時期にあたる場所。
- hidden(どの段にも出さない): 見頃を過ぎた・古くて時期の外・見込みが分からない・対象の日より前に拝観や営業が終わる場所。
数(日数・か所数・種の数)は data/ask/guide_mode.yaml の page_tiers(21 日・8 か所・4 種。本人の決定 2026-12-20)。"""
import re
import unicodedata
from datetime import date, timedelta

TIERS = ("this_year", "typical")
PHOTO_THEME = {"birds": "野鳥", "flowers": "花", "autumn_leaves": "紅葉"}     # 下の段の種の写真を取るときのテーマ(guide_photos の themes の名前)


def _v(x):
    return x["value"] if isinstance(x, dict) and "value" in x else x


def policy(c=None):
    if c is None:
        from .guide_brief import cfg
        c = cfg()
    return c["page_tiers"]


def first_day(doc):
    """対象の最初の日(資料の dates.periods の最初。無ければ今日)。"""
    d = doc.get("dates") or {}
    for p in d.get("periods") or []:
        if p and p[0]:
            return date.fromisoformat(str(p[0])[:10])
    return date.fromisoformat(str(d.get("today") or doc.get("now"))[:10])


def _day(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def same_place(fact_place, name):
    """事実の場所が候補と同じか。同じ名前か、名前のあとに括弧の補い(区・市など)が付いたものだけ。"""
    if not fact_place or not name:
        return False
    if fact_place == name:
        return True
    m = re.match(r"^(.*?)[(（]([^()（）]*)[)）]$", fact_place)
    return bool(m) and m.group(1) == name and bool(re.search(r"(区|市|町|村|都|県)$", m.group(2)))


def place_facts(name, facts):
    return [f for f in facts or [] if same_place(f.get("place"), name)]


def _same_where(a, b):
    """(都道府県, 市区町村) の 2 つが同じ場所とみてよいか。欠けている欄は比べない。市区町村は片方がもう片方で始まれば同じ
    (「相模原市」と「相模原市南区」のように、区まで書いた行と書かない行がある)。"""
    (pa, ca), (pb, cb) = a, b
    if pa and pb and pa != pb:
        return False
    return not (ca and cb) or ca.startswith(cb) or cb.startswith(ca)


def _apart(wheres):
    """同じ名前の候補の中に、別の場所とみるべき組(都道府県か市区町村が食い違う)があるか。"""
    w = list(wheres)
    return any(not _same_where(w[i], w[j]) for i in range(len(w)) for j in range(i + 1, len(w)))


def facts_for(r, cands, facts):
    """候補 r の場所の事実(2026-12-20 指示書 biyori-auto 第2部: 場所を名前ではなく id で引く)。
    同じ名前で、都道府県・市区町村の違う候補がほかにあるときは(別の場所)、名前だけの事実はどちらの場所か分からないので使わず、
    括弧の補い(区・市など)が r の市区町村と同じ事実だけを使う(同じ名前の 2 つの場所の値が混ざらない)。
    同じ名前・同じ市区町村で場所 id だけ違う候補(同じ場所が花と紅葉の 2 つの対象で出るときなど)は、同じ場所として名前の事実を使う。"""
    name = (r or {}).get("name")
    rows = place_facts(name, facts)
    wheres = {(c.get("prefecture"), c.get("city")) for c in cands or [] if c.get("name") == name}
    if not _apart(wheres):
        return rows
    city = (r or {}).get("city") or ""
    out = []
    for f in rows:
        m = re.match(r"^(.*?)[(（]([^()（）]*)[)）]$", f.get("place") or "")
        if m and city and m.group(2) == city:
            out.append(f)
    return out


def status_of(name, facts):
    """その場所のいちばん新しい今年の現況の事実 → {state(原文), date, source, url, fact} か None(2-4: コンシェルが読む)。"""
    return _status_from(place_facts(name, facts))


def notice_only(f):
    """様子を書いていない記録(休園のお知らせだけ。状態不明)の現況の事実か。今の様子・今年の裏づけには数えない(休園の判断には使う。2026-12-26)。"""
    if f.get("closed_days"):                                    # 2026-12-26: 対象の日が休みの、園の一部の記録(year_end_open.mark_facts)
        return True
    unknown = policy()["unknown_states"]
    fl = f.get("fields") or {}
    return f.get("kind") == "current" and (("state" in fl and (not fl["state"] or fl["state"] in unknown)) or bool(re.search(r"[:：]\s*状態不明", f.get("content") or "")))


def _status_from(rows):
    rows = [f for f in rows if f.get("kind") == "current" and _day(f.get("observed")) and not notice_only(f)]
    if not rows:
        return None
    f = max(rows, key=lambda f: (str(f.get("observed"))[:10], str(f.get("read_at") or "")))
    st = (f.get("fields") or {}).get("state") or f.get("content")
    return {"state": st, "date": str(f["observed"])[:10], "source": f.get("source"), "url": f.get("url"), "fact": f.get("id")}


def last_day(doc):
    """対象の最後の日(資料の dates.periods の最初の期間の終わり。無ければ最初の日)。"""
    d = first_day(doc)
    for p in (doc.get("dates") or {}).get("periods") or []:
        if p and p[0]:
            return max(d, _day(p[-1]) or d)
    return d


def closed_span(name, facts, day, last, P):
    """対象の日が全部、年末年始などの休園の期間に入る場所 → {until(休みの前の日), text, fact} か None。
    園の中の施設だけの休み(センター・温室など)と、1 日でも開いている期間には当てない。年の無い期間は「年末年始」「年内」の文だけ読む。"""
    S = P.get("closed_span") or {}
    if not S.get("enabled"):
        return None
    for f in place_facts(name, facts):
        text = re.sub(r"^[^:：]*[:：]\s*", "", unicodedata.normalize("NFKC", f.get("content") or ""), count=1)
        for rx in S["res"]:
            m = re.search(rx, text)
            if not m or re.search(S["unless_re"], text[:m.end()]):
                continue
            g = m.groupdict()
            if not g.get("y") and not re.search(S["yearless_re"], text):
                continue
            for y in ([int(g["y"])] if g.get("y") else [day.year - 1, day.year]):
                try:
                    a = date(y, int(g["m"]), int(g["d"]))
                    b = date(y, int(g["m2"] or g["m"]), int(g["d2"]))
                    b = b if b >= a else b.replace(year=y + 1)
                except ValueError:
                    continue
                if a <= day and last <= b:
                    return {"until": (a - timedelta(days=1)).isoformat(), "text": m.group(0), "fact": f.get("id")}
    return None


def closed_rule(r, P):
    """候補 r の休園日の決まり → {text, url, publisher, checked_on} か None。観察の名所(spots.yaml)の closed:、無ければ closed_days.places(名前と都県がちょうど同じもの)。
    園の中の施設だけの休み(facility・open_note のあるもの)は、園内に入れるので None。"""
    S = P.get("closed_days") or {}
    if not S.get("enabled"):
        return None
    pid = str(r.get("place_id") or "").split(":", 1)[-1]
    sp = _spots()
    s = (sp.get(pid) or next((x for x in sp.values() if x.get("catalog_ref") == pid and x.get("closed")), None)) if pid else None
    s = s if (s or {}).get("closed") else next((x for x in sp.values() if x.get("closed") and x.get("name") == r.get("name") and x.get("prefecture") == r.get("prefecture")), s)
    cl = (s or {}).get("closed") or next((x for x in S.get("places") or [] if x["name"] == r.get("name") and x["prefecture"] == r.get("prefecture")), None)
    from . import closures as C
    if not cl or not cl.get("text") or cl.get("facility") or cl.get("open_note") or C.parse(cl["text"])["facility"]:
        return None
    return {**cl, "publisher": cl.get("publisher") or (s or {}).get("name")}


def closed_days(r, facts, day, last, P):
    """対象の日が全部、休園日の決まりで休みの場所 → {until(その前の開いている日), text, fact} か None。1 日でも開いている・読めない日があれば None。"""
    cl = closed_rule(r, P)
    if not cl:
        return None
    from . import closures as C
    find = lambda t: next((f.get("id") for f in place_facts(r.get("name"), facts) if t in (f.get("content") or "")), None)
    fact = find(cl["text"])
    if C.evaluate(cl["text"], day)["reason"] == "suspended":         # 2026-12-27: 「当面の間休止」は終わりの日が無い。期間の長さによらず休みで、前の開いている日も分からない
        return {"until": None, "text": P["closed_days"]["suspended_notice"].format(text=cl["text"]), "fact": fact}
    days = [day + timedelta(days=i) for i in range((last - day).days + 1)]
    if len(days) > P["closed_days"]["max_days"]:
        return None
    got = [C.evaluate_rule(cl, d) for d in days]
    if not all(e["closed"] is True for e in got):
        return None
    rule = "、".join(dict.fromkeys(e["text"] for e in got))            # 当てはまった決まり(月で変わる曜日の決まりは、その原文。2026-12-27)
    if rule != cl["text"]:
        fact = find(rule)
    prev = day - timedelta(days=1)
    while C.evaluate_rule(cl, prev)["closed"] is True and (day - prev).days < 60:
        prev -= timedelta(days=1)
    return {"until": prev.isoformat(), "text": P["closed_days"]["notice"].format(days="・".join(f"{d.month}/{d.day}" for d in days)), "fact": fact,
            **({"rule": rule} if rule != cl["text"] else {})}


def suspended_named(question, day, P):
    """質問の文に名前のある場所のうち、「当面の間休止」のもの → [{name, text, url, publisher}]。"""
    from . import closures as C
    S = P.get("closed_days") or {}
    if not S.get("enabled"):
        return []
    rows = [{"name": s["name"], **s["closed"]} for s in _spots().values() if isinstance(s.get("closed"), dict)] + list(S.get("places") or [])
    return [{**x, "publisher": x.get("publisher") or x["name"]} for x in rows
            if x["name"] in (question or "") and C.evaluate(x.get("text") or "", day)["reason"] == "suspended"]


def closed_of(name, facts, day, P):
    """対象の最初の日より前に拝観・営業などが終わる場所 → {until, text, fact} か None。
    「年内の」が付いた期間は、その年のうちの日だけを閉まっているとみなす(年が明けたら開くため)。"""
    rx = re.compile(P["closure_re"])
    for f in place_facts(name, facts):
        obs = _day(f.get("observed"))
        for text in ((f.get("fields") or {}).get("state"), f.get("content")):
            m = rx.search(text or "")
            if not m or not obs:
                continue
            mo, dd = int(m.group("m")), int(m.group("d"))
            yr = obs.year if mo >= obs.month else obs.year + 1
            try:
                until = date(yr, mo, dd)
            except ValueError:
                continue
            if until < day and (not m.group("year_end") or day.year == until.year):
                return {"until": until.isoformat(), "text": m.group(0), "fact": f.get("id")}
    return None


def flower_names():
    """名所カタログ・名所の一覧にある花の種類の名前(記録の文から、どの花の記録かを読むため)。"""
    global _FLOWERS
    if _FLOWERS is None:
        from . import observations as O
        _FLOWERS = frozenset(k for x in O.all_candidates("flowers") for k in x.get("flower_kinds") or [] if len(k) >= 2)
    return _FLOWERS


_FLOWERS = None


def kinds_of(f):
    """現況の事実が書いている花の名前の集まり(記録の花の種類と、状態の原文)。"""
    text = f"{f.get('record_kind') or ''} {(f.get('fields') or {}).get('state') or ''}"
    return {k for k in flower_names() if k in text}


def newest_evidence(r, rows, day, P):
    """候補の現況(状態の語が読める記録)より新しい、公式の今年の記録 → "this_year"・"past"・None(無い・どちらとも言えない)。
    2026-12-26: 花だよりの一覧や「色を楽しめる所が残る」のように、状態の語では読めない記録が新しいとき、古い記録の状態だけで段を決めないため。
    対象(紅葉・花)の分かる事実だけを見る。原文の無い記録(休園のお知らせだけ)・予想・月別の一覧・行事だけの記録は数えない。"""
    N = P.get("newest")
    if not N or r.get("subject") not in ("flowers", "autumn_leaves"):
        return None
    from . import current_status as CS
    known = r.get("current_state") and r.get("current_state") not in P["unknown_states"]
    od = _day(r.get("current_date")) if known else None
    ended = set()
    for f in sorted(rows, key=lambda f: str(f.get("observed") or "")[:10], reverse=True):
        d, fl = _day(f.get("observed")), f.get("fields") or {}
        raw = str(fl.get("state") or "").strip()
        if f.get("kind") != "current" or f.get("source_class") != "official" or f.get("subject") != r["subject"] or not d or not raw or f.get("closed_days"):
            continue
        if (day - d).days >= _v(P["stale_days"]) or (od and d <= od):
            break
        if fl.get("state_norm") in P["hidden_states"] or re.search(N["ended_re"], raw):
            if r["subject"] == "autumn_leaves" and not fl.get("part"):
                return "past"
            if not kinds_of(f):
                return None                                    # 何の花が終わったか分からなければ、その前の記録で「今年の裏づけ」にしない
            ended |= kinds_of(f)
            continue
        if re.search(N["not_evidence_re"], raw) or CS.event_only(raw):
            continue
        if re.search(N["list_re"], raw) and not kinds_of(f):
            continue
        if kinds_of(f) and kinds_of(f) <= ended:
            continue
        return "this_year"
    return None


def other_flower_now(r, rows, day, P):
    """(7) 候補の「過ぎている見込み」が、記録に書いてある花とは別の花の例年の時期から出たものか。
    新しい公式の記録が花の名前つきで見頃と書き、その場所の例年の事実がどれもその花のことではない(別の花の名前を書いている)ときだけ True(2026-12-26)。"""
    if r.get("subject") != "flowers":
        return False
    typ = " ".join(str(f.get("content") or "").split(": ", 1)[-1] for f in rows if f.get("kind") == "typical")
    named = {k for k in flower_names() if k in typ}
    for f in rows:
        d, fl = _day(f.get("observed")), f.get("fields") or {}
        kinds = kinds_of(f)
        if f.get("kind") == "current" and f.get("source_class") == "official" and f.get("subject") in (None, "flowers") and d and 0 <= (day - d).days < _v(P["stale_days"]) \
                and fl.get("state_norm") == "見頃" and kinds and named and not any(k in typ for k in kinds):
            return True
    return False


def none_seen(r, rows, P):
    """野鳥の候補の、いちばん新しい公式の記録が「0羽」「見られません」だけか(その場所の一部だけの記録は見ない)。"""
    N = P.get("none_seen")
    if not N or r.get("subject") != "birds":
        return False
    own = [f for f in rows if f.get("kind") == "current" and f.get("source_class") == "official" and _day(f.get("observed"))
           and f.get("subject") in (None, "birds") and not (f.get("fields") or {}).get("part") and str((f.get("fields") or {}).get("state") or "").strip()]
    if not own:
        return False
    d = max(str(f["observed"])[:10] for f in own)
    texts = [f["fields"]["state"] for f in own if str(f["observed"])[:10] == d]
    return all(re.search(N["re"], t) and not re.search(N["unless_re"], t) for t in texts)


def hidden_advice(brief, names):
    """答えの場所の行の名前のうち、ページでは出さない場所 → 警告の文の一覧(照合の結果に添える。止めない)。"""
    b = (brief or {}).get("page_tiers") or {}
    seen = {x["name"] for x in b.get("shown") or []} | set(b.get("more") or [])
    why = {x["name"]: x.get("why") for x in b.get("hidden") or [] if x.get("name") not in seen}
    P = policy()
    out = []
    for n in dict.fromkeys(names):
        key = n if n in why else re.sub(r"[(（].*$", "", n).strip()
        if key in why:
            out.append(P["hidden_advice"].format(name=n, why=P["hidden_why"].get(why[key], P["hidden_why"]["unknown"])))
    return out


def tier_of(r, facts, day, P, rows=None, last=None, skip_closed=False):
    """→ (段, 理由, 閉まる期間か None)。skip_closed: 閉まることを見ない段(休みでなければ出ていたか)。rows: この候補の場所の事実(省くと名前で引く)。last: 対象の最後の日(省くと最初の日)。"""
    closed = None if skip_closed else closed_of(r.get("name"), facts, day, P) or closed_span(r.get("name"), facts, day, last or day, P) \
        or closed_days(r, facts, day, last or day, P)
    if closed and closed["until"] is None:                      # 2026-12-27: 「当面の間休止」の場所は、見頃の外でも「注意」に出し続けない(休みでなければ出ていたときだけ、休みと書く)
        t = tier_of(r, facts, day, P, rows, last, skip_closed=True)
        if t[0] == "hidden":
            return t
    if closed:
        return "hidden", "closed", closed
    st, od = r.get("current_state"), _day(r.get("current_date"))
    rows = place_facts(r.get("name"), facts) if rows is None else rows
    if (r.get("outlook") in P["past_outlooks"] and not other_flower_now(r, rows, day, P)) or st in P["hidden_states"]:
        return "hidden", "past", None
    if none_seen(r, rows, P):
        return "hidden", "none_seen", None
    newer = newest_evidence(r, rows, day, P)
    if newer:
        return ("this_year", None, None) if newer == "this_year" else ("hidden", "past", None)
    fresh = od is not None and (day - od).days < _v(P["stale_days"])
    known = st not in P["unknown_states"] or r.get("subject") in P["unknown_ok_subjects"]
    cur = [f for f in rows if f.get("kind") == "current"]
    if cur and all(notice_only(f) for f in cur):
        known = False                                              # 休園のお知らせだけの記録は、今年の裏づけにしない
    if r.get("basis") == "current" and fresh and known and st:
        return "this_year", None, None
    if r.get("outlook") in (P["in_season_outlooks_by_subject"].get(r.get("subject")) or P["in_season_outlooks"]):
        return "typical", None, None
    return "hidden", "stale" if od is not None else "unknown", None


def _order(r):
    return (not r.get("chosen"), r.get("rank") is None, r.get("rank") or 0)


def _far_last(names, rows):
    """「ほかに」の並び: 距離の分からない場所(地図にも出せない)をうしろに回す。それぞれの中の順(新しい記録が先)は変えない。"""
    from .guide_brief import cfg
    none = cfg()["distance"]["estimated_label"]                    # 「距離は未計算」

    def unknown(n):
        r = rows.get(n) or {}
        return r.get("distance_km") is None and (r.get("distance_text") or none) == none
    return sorted(names, key=unknown)


def assign(doc, c=None):
    """資料の候補に page_tier・page_tier_why(閉まる場所は closed も)を書き、資料に page_tiers の節を足す。→ その節。
    いちばん新しい今年の現況(status)は、候補の行ではなく節の status {場所の名前: …} に書く(候補の行は事実から変えない決まり)。"""
    P = policy(c)
    day = first_day(doc)
    facts = doc.get("facts") or []
    rows = {t: [] for t in TIERS}
    hidden, status, by_id = [], {}, {}
    cands = doc.get("candidates") or []
    for r in cands:
        t, why, closed = tier_of(r, facts, day, P, facts_for(r, cands, facts), last_day(doc))
        r["page_tier"], r["page_tier_why"] = t, why
        if closed:
            r["closed"] = closed
        st = status_of(r.get("name"), facts)
        if st:
            status[r.get("name")] = st                                  # 名前で引く今までの形(古い読み手・コンシェルのため残す)
        if r.get("place_id"):                                          # 2026-12-20(第2部): 場所 id で引く形。同じ名前の場所は混ぜない
            st_id = _status_from(facts_for(r, cands, facts))
            if st_id:
                by_id[r["place_id"]] = st_id
        if t in rows:
            rows[t].append(r)
        else:
            hidden.append({"name": r.get("name"), "subject": r.get("subject"), "why": why, **({"closed": closed} if closed else {})})
    rows["this_year"].sort(key=lambda r: str(r.get("current_date") or ""), reverse=True)    # 新しい日付から
    rows["this_year"].sort(key=lambda r: not r.get("chosen"))                              # 答えに選んだ場所を先に(同じなら日付の順のまま)
    rows["typical"].sort(key=_order)
    cap = _v(P["max_places"])
    order = [(r, t) for t in TIERS for r in rows[t] if r.get("chosen")]          # 答えに選んだ場所を先に
    rest = {t: [r for r in rows[t] if not r.get("chosen")] for t in TIERS}
    while rest["this_year"] or rest["typical"]:                                   # 残りは上の段と下の段を 1 つずつ交互に(両方の段が出るように)
        for t in TIERS:
            if rest[t]:
                order.append((rest[t].pop(0), t))
    shown, more = [], []
    for r, t in order:
        (shown if len(shown) < cap else more).append({"name": r.get("name"), "subject": r.get("subject"), "tier": t})
    L = P["labels"]
    notices = [P["closed_notice"].format(name=x["name"], text=x["closed"]["text"]) for x in hidden if x.get("closed")]
    block = {"first_day": day.isoformat(), "stale_days": _v(P["stale_days"]), "max_places": cap, "max_species": _v(P["max_species"]),
             "shown": shown, "more": _far_last([x["name"] for x in more], {r.get("name"): r for r, _t in order}), "hidden": hidden, "notices": notices, "status": status,
             "status_by_id": by_id,
             "labels": {"this_year": L["this_year"], "typical": L["typical"], "typical_badge": L["typical_badge"]}}
    doc["page_tiers"] = block
    return block


def plain_reasons(cands, c=None):
    """(6) 今年の裏づけがある段なのに「選ばなかった: 今年の情報がない」「現況なし」「過ぎている見込み」と書いてある候補の、文だけを直す(点数・順位・段は変えない)。
    2026-12-26(指示書 newyear 第3部): 「現況なし」「過ぎている見込み」も。状態の語(見頃など)が読めている候補には、見頃かどうか書かれていない、とは書かない。"""
    from . import answer_plan as AP
    R, P = AP.load_policy()["reasons"], policy(c)
    for r in cands:
        why = r.get("not_chosen_reason")
        if r.get("page_tier") != "this_year" or why not in (R["no_this_year"], R["no_current"], R["past_expected"]):
            continue
        known = r.get("current_state") and r["current_state"] not in P["unknown_states"]
        r["not_chosen_reason"] = P["reason_other_season"] if why == R["past_expected"] else P["reason_this_year_known"] if known else P["reason_this_year"]


def outlook_text(r, c=None):
    """候補の行に書く見込みの文。今年の裏づけがある段なのに「見頃を過ぎている見込み」のときは、別の花の時期のことだと分かる文にする(資料の値 outlook は変えない)。"""
    P = policy(c)
    if r.get("page_tier") != "this_year":
        return r.get("outlook")
    if r.get("outlook") in P["past_outlooks"]:
        return P["outlook_other_season"]
    if r.get("outlook") in P["early_outlooks"] and r.get("current_state") not in P["early_states"]:      # 2026-12-27(1-4-2): 今年の花の記録があるのに「見頃はまだ先」とだけ書かない(記録が「見頃前」なら、そのまま)
        return P["outlook_early_season"]
    return r.get("outlook")


def chosen_text(r, c=None):
    """候補の行の「選んだ」。点数で選んでも段が「出さない」なら、出さない場所だと分かる文にする(資料の値 chosen・点数・段は変えない。2026-12-27(1-4-1))。"""
    P = policy(c)
    if r.get("page_tier") != "hidden":
        return P["chosen_label"]
    return P["chosen_hidden"].format(why=P["hidden_why"].get(r.get("page_tier_why"), P["hidden_why"]["unknown"]))


def md_lines(doc):
    """資料の Markdown の節(答える側が読む。閉まる場所はすすめない)。"""
    b = doc.get("page_tiers")
    if not b:
        return []
    P = policy()
    M = P["md"]
    out = [M["heading"], "", M["lead"].format(day=b["first_day"], days=b["stale_days"], n=b["max_places"])]
    for t in TIERS:
        names = [x["name"] for x in b["shown"] if x["tier"] == t]
        if names:
            out.append(M["row"].format(label=b["labels"][t], names="・".join(names)))
    if b["more"]:
        out.append(M["more"].format(names="・".join(b["more"])))
    for x in b["hidden"]:
        if x.get("closed"):
            out.append(M["closed"].format(name=x["name"], text=x["closed"]["text"], fact=x["closed"]["fact"]).replace("[None]", ""))
    out_names = {x["name"] for x in b["shown"]} | set(b["more"])
    hid = [x["name"] for x in b["hidden"] if not x.get("closed") and x["name"] not in out_names]
    if hid:
        out.append(M["hidden"].format(names="・".join(hid)))
    return out + [""]


# ---- ページの側(guide_answer_page.make が使う) ----

CSS = """
.tier-head { font-weight: bold; color: #2F7D4F; margin: 1rem 0 0.3rem; }
.tier-badge { display: inline-block; font-size: 0.8rem; color: #7A5A00; background: #FFF4D6; border: 1px solid #EBD9A0; border-radius: 4px; padding: 0.1rem 0.4rem; margin: 0.2rem 0; }
.tier-typical.small .place-photo { --place-photo-max-w: 220px; }
.tier-typical.small .icons li.photo { width: 4rem; }
.tier-typical.small .icons li.photo .ph { width: 2.8rem; height: 2.8rem; }
.tier-typical.small h3 { font-size: 1rem; }
.species-label { font-size: 0.85rem; margin: 0.3rem 0 0; }
p.more { font-size: 0.9rem; }
"""


def _catalog(subject):
    from . import yamlcache
    from .paths import DATA_FILES_DIR
    p = DATA_FILES_DIR / "catalog" / f"{subject}.yaml"
    try:
        return {e["id"]: e for e in (yamlcache.load(p) or {}).get("entries") or []}
    except (OSError, ValueError, TypeError):
        return {}


def _spots():
    from . import yamlcache
    from .paths import DATA_FILES_DIR
    try:
        return {s["id"]: s for s in (yamlcache.load(DATA_FILES_DIR / "observations" / "spots.yaml") or {}).get("spots") or []}
    except (OSError, ValueError, TypeError):
        return {}


def catalog_entry(r):
    """候補の名所カタログの行(観察の名所なら catalog_ref の先)。無ければ None。"""
    pid = str(r.get("place_id") or "").split(":", 1)[-1]
    subject = r.get("subject")
    if not pid or subject not in ("flowers", "autumn_leaves", "birds"):
        return None
    if pid.startswith("obs-"):
        s = _spots().get(pid) or {}
        pid = s.get("catalog_ref") or ""
    return _catalog(subject).get(pid)


def _in_window(w, day):
    """花の時期の窓(MM-DD〜MM-DD。年をまたぐものも)に、その日が入るか。"""
    try:
        s, e, d = w["start"], w["end"], day.strftime("%m-%d")
    except (KeyError, AttributeError):
        return False
    return s <= d <= e if s <= e else (d >= s or d <= e)


def typical_species(r, brief, n):
    """下の段の「例年見られる種」→ (種の名前の一覧, 出どころの文か None)。
    野鳥: 地域の観察記録(iNaturalist の集計。資料の seasonal_obs の同じ地域)。花: 名所カタログの花の種類。紅葉: 名所カタログの木の種類。"""
    subject = r.get("subject")
    if subject == "birds":
        for o in brief.get("seasonal_obs") or []:
            if o.get("category") == "birds" and o.get("region") and o.get("region") == r.get("group"):
                return list(o.get("species") or [])[:n], o.get("source")
        return [], None
    e = catalog_entry(r) or {}
    if subject == "flowers":
        day = first_day(brief)                                    # 花の時期の窓に対象の日が入る種類だけ(窓の無い種類は時期が分からないので出さない)
        kinds = [w.get("kind") for w in e.get("flower_windows") or [] if w.get("kind") and _in_window(w, day)]
        return list(dict.fromkeys(kinds))[:n], None
    if subject == "autumn_leaves":
        return list(e.get("species") or [])[:n], None
    return [], None


def _rows_of(r, brief, name=None):
    """候補の行 r の場所の事実(場所 id があれば、同じ名前のほかの場所を混ぜない)。"""
    if r and r.get("place_id"):
        return facts_for(r, brief.get("candidates"), brief.get("facts"))
    return place_facts(name or (r or {}).get("name"), brief.get("facts"))


def _about(f, r, brief, subject=None, kinds=()):
    """事実 f が、候補 r の対象 subject(省くと r の対象)のことか(2026-12-26 指示書 newyear 第6部 2)。
    対象の書いていない事実は、その場所の候補の対象が 1 つだけのときに限って使う(高尾山の「11月中旬〜12月上旬」を氷の花のマークに出さない)。
    kinds: 文に書いた花の名前。事実がほかの花の名前だけを書いていれば、別の種の話なので使わない。"""
    want = subject or (r or {}).get("subject")
    if f.get("subject"):
        if want and f["subject"] != want:
            return False
    else:
        subs = {x.get("subject") for x in brief.get("candidates") or [] if x.get("name") == (r or {}).get("name") and x.get("subject")} | ({want} if want else set())
        if len(subs) > 1:
            return False
    own = _kinds_in(f)
    return not (kinds and own and not (set(kinds) & own))


def _kinds_in(f):
    """事実に書いてある花の名前(原文・状態・花の種類)。"""
    return kinds_of(f) | {k for k in flower_names() if k in str(f.get("content") or "")}


def _typical_of(f):
    t = re.sub(r"^例年\s*", "", f["content"].split(": ", 1)[-1])
    return plain_typical(t, f.get("source")), f.get("source")


def typical_fact(name, brief, r=None, subject=None, kinds=()):
    """例年の見頃の事実(資料の事実の kind typical)のうち、候補 r と同じ対象の最初のもの か None。"""
    for f in _rows_of(r, brief, name):
        if f.get("kind") == "typical" and f.get("content") and (r is None or _about(f, r, brief, subject, kinds)):
            return f
    return None


def typical_text(name, brief, r=None):
    """例年の見頃の事実 → (文, 出典名) か None。候補の行 r を渡すと、同じ名前のほかの場所(2026-12-20 第2部)・同じ場所の別の対象の事実を使わない。"""
    f = typical_fact(name, brief, r)
    return _typical_of(f) if f else None


def plain_typical(t, source=None):
    """例年の文の、記録の書き方を利用者の言葉にする(2026-12-26)。文の頭の出どころ(「公式: 」、出典名の頭と同じ「国民公園協会: 」)は、
    後ろに出典名を書くので外す。「12月の欄に紅葉(カエデ、ハナノキなど)」→「12月にカエデやハナノキなどの紅葉が案内されています」。ほかの文は変えない。"""
    head, sep, rest = t.partition(": ")
    if sep and rest and (head == "公式" or (source and str(source).startswith(head))):
        t = rest
    C = policy()["labels"]["typical_column"]
    m = re.match(C["re"], t)
    if not m:
        return t
    kinds = [x for x in re.split(r"[、・,]", m["kinds"].strip()) if x.strip()]
    names = "や".join(kinds[:2]) + "".join("、" + x for x in kinds[2:])
    return C["text"].format(month=m["month"], kinds=names + (C["more"] if m["more"] else ""), what=m["what"].strip())


def plain_typical_line(line):
    """(8) 控えの答えの「例年の見頃: 国民公園協会: 12月の欄に紅葉(カエデ、ハナノキなど)」→「例年は12月にカエデやハナノキなどの紅葉が案内されています」。ほかの文は変えない。"""
    m = re.match(r"^例年の見頃: (?P<body>(?:[^:：]{1,30}: )?\d{1,2}月.*?)(?P<tail>(?:[(（]今年の[^()（）]*[)）])?。?)$", line or "")
    if not m:
        return line
    body = m["body"]
    got = plain_typical(body.split(": ", 1)[-1])
    return f"例年は{got}{m['tail']}" if got != body.split(": ", 1)[-1] else line


def without_ended(text, observed, day):
    """様子の原文から、対象の日より前に終わる期間の案内の文(「早朝開園を予定(期間: 12月24日〜27日)」)を外す。全部外れるときは元のまま(2026-12-26)。"""
    d = _day(observed)
    if not d or not text:
        return text

    def over(s):
        t = unicodedata.normalize("NFKC", s).replace("〜", "~").replace("～", "~")
        return notice_over(re.sub(r"(\d{1,2})月(\d{1,2})日?\s*~\s*(\d{1,2})日", r"\1月\2日~\1月\3日", t), d, day)      # 終わりの月の省略(12月24日〜27日)
    keep = [s for s in re.findall(r"[^。]+。?", text) if not over(s)]
    return "".join(keep).strip() or text


def _state_text(f, day=None):
    """現況の事実 → マークの文(原文と日付・出典)。途中で切れたまま残っている原文は、文の切れ目までにする。day(対象の最初の日)より前に終わる案内の文は外す。"""
    from . import observations as O
    st = (f.get("fields") or {}).get("state")
    if not st:                                                      # 原文の欄が無い事実(候補の行から作った控えの行)は、中身の文から場所と「(…時点、出典)」を外す
        st = re.sub(r"[(（][^()（）]*時点[^()（）]*[)）]\s*$", "", str(f.get("content") or "").split(": ", 1)[-1])
    st = without_ended(st, f.get("observed"), day) if day else st
    d = _day(f.get("observed"))
    when = f"{d.month}月{d.day}日時点" if d else ""
    tail = "・".join(x for x in (when, f.get("source")) if x)
    return O.mend_cut(st) + (f"({tail})" if tail else "")


def radar_fact(r, brief, subject=None, line=None, cited=()):
    """マークの文に使う事実 → 資料の事実 か None(2026-12-26 指示書 newyear 第6部 2)。
    1. 答えのその行(line)が印で引いた事実(cited)のうち、この場所の、節の対象(subject)のもの(無ければこの場所のほかの引いた事実)。
    2. 引いた事実が無いときは、同じ対象・同じ種の、今年のいちばん新しい記録(上の段)か例年の時期(下の段)。"""
    this_year = r.get("page_tier") == "this_year"
    rows = _rows_of(r, brief)
    order = {i: n for n, i in enumerate(cited or ())}
    mine = sorted((f for f in rows if f.get("id") in order and f.get("kind") in ("current", "typical") and not notice_only(f)), key=lambda f: order[f["id"]])
    if mine:
        want = subject or r.get("subject")
        mine.sort(key=lambda f: ((f["kind"] == "current") != this_year, f.get("subject") not in (want, None)))
        return mine[0]
    kinds = {k for k in flower_names() if k in (line or "")}
    if not this_year:
        return typical_fact(r.get("name"), brief, r, subject, kinds)
    now = [f for f in rows if f.get("kind") == "current" and _day(f.get("observed")) and not notice_only(f) and _about(f, r, brief, subject, kinds)]
    return max(now, key=lambda f: (str(f["observed"])[:10], str(f.get("read_at") or "")), default=None)


def radar_state(r, brief, subject=None, line=None, cited=()):
    """レーダーのマークを押したときの「今の様子」: 今年の現況の原文と日付・出典か、「例年の目安」と例年の時期。どちらも無ければ空(名前と種だけ)。"""
    P = policy()
    f = radar_fact(r, brief, subject, line, cited)
    if f:
        return _state_text(f, first_day(brief)) if f["kind"] == "current" else P["labels"]["typical_badge"].split("・")[0] + ": " + _typical_of(f)[0]
    st = r.get("current_state")
    same = subject in (None, r.get("subject"))
    if r.get("page_tier") == "this_year" and same and st and st not in P["unknown_states"] and not any(x.get("kind") == "current" for x in _rows_of(r, brief)):
        return st                                                   # 記録の事実が資料に無い場所だけ、候補の行の状態の語
    return ""


def status_for(r, brief):
    """候補の行のいちばん新しい今年の現況。場所 id があり、資料に status_by_id があれば id で引く(2026-12-20 第2部)。
    status_by_id の無い古い資料と、id の無い場所は、今までどおり名前で引く。"""
    b = brief.get("page_tiers") or {}
    by_id = b.get("status_by_id")
    if by_id is not None and r.get("place_id"):
        return by_id.get(r["place_id"])
    return (b.get("status") or {}).get(r.get("name"))


def _seen_day(r, brief):
    """「ほかに」に書く日付。様子を書いた、いちばん新しい今年の記録の日。休園のお知らせだけの記録(状態不明)の日は使わない(2026-12-26)。"""
    rows = [f for f in facts_for(r, brief.get("candidates") or [], brief.get("facts") or []) if f.get("kind") == "current" and _day(f.get("observed"))]
    seen = [f for f in rows if not notice_only(f)]
    if rows:
        return max((_day(f["observed"]) for f in seen), default=None)
    return _day((status_for(r, brief) or {}).get("date"))


def mark_key_of(r):
    """候補の行 → レーダーのマークの鍵(ページの文の名前ではなく、候補の行から。2026-12-20)。"""
    return mark_key(r.get("place_id"), r.get("name"))


def mark_key(place_id, name):
    """レーダーのマークと、その場所の記録を結ぶ鍵: 場所 id(無ければ「name:名前」)。"""
    return place_id if place_id else "name:" + (name or "")


def radar_sources(brief):
    """レーダーのマークの押したときの文(data-s・data-p)の数字の出どころ → {mark_key: [文]}(check_page の C)。
    その場所の今年の現況(status_for と、資料にあるその場所の記録)・候補の行の現況・その場所の例年の事実(typical)だけ。ほかの場所の値は入れない。
    ページの作り方(page_plan がどの事実を選んだか)からは決めない(2026-12-26: 作る側が出どころを渡すと、確かめにならない)。"""
    out = {}
    for r in brief.get("candidates") or []:
        if r.get("page_tier") not in TIERS:
            continue
        texts = []
        st = status_for(r, brief)
        if st:
            texts += [str(st.get(k) or "") for k in ("state", "date", "source")]
        texts += [str(r.get("current_state") or ""), str(r.get("current_date") or "")]
        rows = facts_for(r, brief.get("candidates"), brief.get("facts")) if r.get("place_id") else place_facts(r.get("name"), brief.get("facts"))
        texts += [str(f.get("content") or "") + " " + str(f.get("source") or "") for f in rows if f.get("kind") == "typical"]
        texts += [" ".join(str(f.get(k) or "") for k in ("content", "observed", "source")) for f in rows if f.get("kind") == "current" and not notice_only(f)]
        out.setdefault(mark_key(r.get("place_id"), r.get("name")), []).extend(t for t in texts if t)
    return out


def _loose(a, b):
    return bool(a) and bool(b) and (a == b or a in b or b in a)


def badge_conflicts(brief, text, typical_names, cited):
    """本文に、印のついた今年の現況の日付(「12月24日」)を書いた場所に「今年の様子は未確認」の札が付くとき → 警告の文の一覧(公開は止めない)。
    cited: 合格した下書きの印の id。"""
    from .guide_brief import values
    P = policy()
    day = first_day(brief)
    facts = [f for f in brief.get("facts") or [] if f.get("id") in set(cited or []) and f.get("kind") == "current" and _day(f.get("observed"))
             and 0 <= (day - _day(f["observed"])).days < _v(P["stale_days"])]
    out = []
    for n in typical_names:
        own = {f"{_day(f['observed']).month}/{_day(f['observed']).day}" for f in facts if same_place(f.get("place"), n)}
        lines = [l for l in (text or "").splitlines() if f"**{n}**" in l]
        hit = sorted(own & {d for l in lines for d in values(l)["dates"]})
        if hit:
            out.append(P["badge_conflict"].format(name=n, md="・".join(hit), badge=P["labels"]["typical_badge"]))
    return out


def notice_over(text, observed, day):
    """案内の文に書いてある期限(「…12月6日まで」「10/31〜12/6」の終わりの日)が、対象の最初の日より前か。期限が読めなければ False(案内の日数の上限は資料の側で見ている)。"""
    t = unicodedata.normalize("NFKC", text or "").replace("〜", "~").replace("～", "~")
    ends = re.findall(r"~\s*(?:翌年)?(?:(\d{4})年)?(\d{1,2})[/月](\d{1,2})", t) + re.findall(r"(?:(\d{4})年)?(\d{1,2})[/月](\d{1,2})日?(?:\([^()]*\))?\s*(?:まで|頃まで)", t)
    if not ends or not observed:
        return False
    out = []
    for y, m, d in ends:
        try:
            out.append(date(int(y) if y else observed.year + (int(m) < observed.month - 6), int(m), int(d)))
        except ValueError:
            return False
    return max(out) < day


def lower_notices(r, brief, text):
    """ページが自分で足す下の段の場所 r の、今も有効な公式の通行止め・閉鎖の案内 → 「注意」に足す文(2026-12-26 指示書 newyear 第4部)。
    資料の、答えに添える案内(must_attach。いちばん新しい公式の案内だけ・解除と古いものは入っていない)だけを使う。答えの文が、その場所の通行止めなどをもう書いていれば出さない。"""
    from .guide_brief import cfg
    N, words = policy().get("lower_notice") or {}, (cfg().get("must_attach") or {}).get("words") or []
    if not N.get("enabled") or any(r["name"] in line and any(w in line for w in words) for line in (text or "").splitlines()):
        return []
    out = []
    for f in _rows_of(r, brief):
        if f.get("kind") != "safety" or not (f.get("fields") or {}).get("must_attach") or f.get("source_class") not in (None, "official"):
            continue
        body = re.sub(N["tail_re"], "", str(f.get("content") or "").split(N["lead"], 1)[-1])
        d = _day(f.get("observed"))
        if body and d and not notice_over(body, d, first_day(brief)):
            out.append(N["text"].format(name=r["name"], notice=body, m=d.month, d=d.day, source=f.get("source") or ""))
    return list(dict.fromkeys(out))


def _answer_lines(text, names):
    """答えの文 → {場所の名前: (その場所の行, 節の対象 か None)}。最初に出る行(ページは 2 回目の行を最初のブロックにまとめる)。"""
    from . import guide_answer_page as GAP
    out, subject = {}, None
    for line in (text or "").splitlines():
        if line.startswith("## "):
            subject = GAP.heading_subject(line[3:], names)
            continue
        for n in names:
            if f"**{n}**" in line:
                out.setdefault(n, (line, subject))
    return out


def _seen_this_year(name, brief, P):
    """候補に無い場所(園の一部の記録だけの場所など)に、対象の日から stale_days 日より新しい今年の様子の記録があるか。"""
    day = first_day(brief)
    return any(f.get("kind") == "current" and _day(f.get("observed")) and not notice_only(f) and (day - _day(f["observed"])).days < _v(P["stale_days"])
               for f in place_facts(name, brief.get("facts")))


def page_plan(brief, text, text_names, cites=None):
    """ページの段の計画 → {lower: [場所の行], more: [名前], typical_names: [上の段の例年の場所], notices: [注意に足す文], labels, small}。
    上の段 = 答えの文の場所(文は変えない)。下の段 = 資料の typical の場所のうち文に無いもの(上の段と合わせて max_places まで)。
    cites: 答えの行(印を外した文)→ その行が引いた事実の id の並び(guide_answer_page.line_cites)。
    資料に段の節が無ければ None(今までのページ)。"""
    b = (brief or {}).get("page_tiers")
    if not b:
        return None
    P = policy()
    cands = [r for r in brief.get("candidates") or [] if r.get("name")]

    lines = _answer_lines(text, text_names)

    def cand_for(n):
        hit = [r for r in cands if r["name"] == n] or [r for r in cands if _loose(r["name"], n)]
        want = lines.get(n, (None, None))[1]
        # 同じ場所が 2 つの対象で出るとき(高尾山の紅葉と氷の花)は、出せるほうの行。その中では答えの節と同じ対象の行(2026-12-26 指示書 newyear 第6部 1)
        hit.sort(key=lambda r: (r.get("page_tier") == "hidden", bool(want) and r.get("subject") != want))
        return hit[0] if hit else None
    used, typical_names = set(), []
    for n in text_names:
        r = cand_for(n)
        if r:
            used.add(r["name"])
        if (r.get("page_tier") == "typical") if r else not _seen_this_year(n, brief, P):       # 候補に無い場所も、今年の記録が無ければ同じ札(2026-12-27)
            typical_names.append(n)
    upper = []                                                    # レーダーの上の段の場所(答えの文の場所のうち、段のあるもの)
    for n in text_names:
        r = cand_for(n)
        if r and r.get("page_tier") in TIERS:
            line, want = lines.get(n, (None, None))
            subject, cited = want or r.get("subject"), (cites or {}).get((line or "").strip()) or ()      # マークの種類は答えの節に合わせる
            upper.append({"name": n, "subject": subject, "tier": r["page_tier"], "lat": r.get("lat"), "lon": r.get("lon"),
                          "place_id": r.get("place_id"), "key": mark_key_of(r),
                          "state": radar_state(r, brief, subject, line, cited)})
    room = max(0, b["max_places"] - len(text_names))
    shown = [x["name"] for x in b["shown"]]
    order = [x["name"] for x in b["shown"] if x["tier"] == "typical"] + [r["name"] for r in cands if r.get("page_tier") == "typical" and r["name"] not in shown]
    lower, more = [], []
    for name in order:
        if name in used or name in lower or name in more:
            continue
        (lower if len(lower) < room else more).append(name)
    L = P["labels"]
    seen_now = list(dict.fromkeys(n for n in [x["name"] for x in b["shown"] if x["tier"] == "this_year"]
                                  + [r["name"] for r in cands if r.get("page_tier") == "this_year"] if n not in used))
    more = _far_last(list(dict.fromkeys(seen_now + more)), {n: cand_for(n) for n in seen_now + more})      # 今年の裏づけがある場所を先に(2026-12-26)。距離の分からない場所はうしろ(2026-12-27)
    from . import event_starts as ES
    from . import year_end_open as YE
    dated = {}
    for n in seen_now:
        d = _seen_day(next((r for r in cands if r["name"] == n and r.get("page_tier") == "this_year"), cand_for(n)), brief)
        if d:
            dated[n] = L["more_date"].format(name=n, m=d.month, d=d.day)
    rows = []
    for name in lower:
        r = cand_for(name)
        sp, sp_src = typical_species(r, brief, b["max_species"])
        tt = typical_text(name, brief, r)
        where = "".join(x for x in (r.get("prefecture"), r.get("city")) if x)
        rows.append({"name": name, "subject": r.get("subject"), "lat": r.get("lat"), "lon": r.get("lon"), "state": radar_state(r, brief),
                     "place_id": r.get("place_id"),
                     "meta": "・".join(x for x in (where, r.get("distance_text")) if x),
                     "typical": L["typical_line"].format(text=tt[0], source=tt[1] or "") if tt else None,
                     "open_note": YE.note_for(brief, name),
                     "event_note": ES.note_for(brief, name),
                     "species": sp, "species_source": sp_src})
    note_part = text.split("## 注意", 1)[1] if "## 注意" in (text or "") else ""
    quiet = YE.no_caution(brief)                                   # 2026-12-26(本人の決定): 休みで外したのではない場所の休みは書かない
    notices = [n for n, x in zip(b["notices"], [h for h in b["hidden"] if h.get("closed")]) if x["name"] not in note_part and x["name"] not in quiet]
    notices += [x for x in YE.page_notices(brief, note_part) if x not in notices]        # 2026-12-26: 年末年始で休みなので外した場所
    for name in lower:
        notices += [x for x in lower_notices(cand_for(name), brief, text) if x not in notices]
    hidden_named = [n for n in text_names if (cand_for(n) or {}).get("page_tier") == "hidden" or (YE.status_in(brief, n) or {}).get("status") == "closed"]   # 答えの文が出さない場所を書いた(ページの確かめでエラー)
    return {"lower": rows, "more": more, "typical_names": typical_names, "notices": notices, "upper": upper, "origin": brief.get("origin"),
            "hidden_named": hidden_named,
            "this_year_head": L["this_year_none"] if text_names and set(text_names) <= set(typical_names) else L["this_year"],      # 今年の裏づけがある場所が 1 つも無ければ、そう名乗らない(2026-12-27)
            "lower_heading": L["typical"], "badge": L["typical_badge"],
            "species_label": L["species"], "more_line": L["more"].format(names="、".join(dated.get(n, n) for n in more)) + YE.more_note(brief, more) if more else None,
            "small": P.get("typical_card", "small") == "small", "before": ["注意"], "css": CSS}
