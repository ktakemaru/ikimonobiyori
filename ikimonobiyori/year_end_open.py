"""年末年始(plan.yaml の dates_default.year_end)の日を聞かれたとき、場所ごとに、その日が開いているかを公式の記載と照らす(本人の指示 2026-12-26)。

- closed: 対象の日が全部休み。おすすめ・レーダー・手元の現況・条件つきの現象に出さず、「## 注意」に書く(照合でも止める)。
  園の中の一部(野川公園の自然観察園など)だけの休みは、その一部の記録だけを使わない。
- partial: 休みの日と開いている日がある。 - open: 公式の記載で、対象の日が開いていると言える。
- no_gate: 門や開園時間のない場所(本人が示した場所だけ)。開園のことは書かず、通行止めなどのお知らせがあれば書く。
- unconfirmed: どちらとも言えない。答えの場所の行・ページの場所に「年末年始の開園は未確認」をコードが付ける。
「開いている」と言えるのは、公式の休みの決まりに年末年始の期間が書いてあってその日が入っていないときか、開園の記載があるときだけ
(曜日の決まりしか無い場所は未確認)。確かめた日が古いものも未確認。推測しない・通信しない。
値と文は guide_mode.yaml の page_tiers.year_end_open。年末年始の日が対象に無ければ、何もしない。"""
import re
from datetime import date, timedelta

SUBJECTS = ("autumn_leaves", "flowers", "birds")


def cfg(c=None):
    from . import page_tiers as PT
    return PT.policy(c).get("year_end_open") or {}


def _window():
    from . import answer_plan as AP
    return AP.load_policy()["dates_default"]["year_end"]


def in_window(d):
    w, md = _window(), d.strftime("%m-%d")
    return w["start"] <= md <= w["end"] if w["start"] <= w["end"] else md >= w["start"] or md <= w["end"]


def target_days(doc):
    """対象の日(資料の最初の期間)が年末年始に 1 日でも入れば、その期間の日の一覧。入らなければ []。"""
    from . import page_tiers as PT
    a, b = PT.first_day(doc), PT.last_day(doc)
    days = [a + timedelta(days=i) for i in range((b - a).days + 1)]
    return days if any(in_window(d) for d in days) else []


def season(days):
    """対象の日が入る年末年始の、はじめから終わりまでの日の一覧。"""
    one = timedelta(days=1)
    a = b = next(d for d in days if in_window(d))
    while in_window(a - one):
        a -= one
    while in_window(b + one):
        b += one
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


def _day(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _same(entry, name):
    """決まりの場所の名前が、候補の名前と同じ場所か(「国営昭和記念公園(日本庭園)」「国営昭和記念公園 かたらいの…」は同じ公園)。"""
    from . import observations as O
    if not entry or not name:
        return False
    return O._key(entry) == O._key(name) or bool(re.match(re.escape(entry) + r"[\s(（]", name))


class Checker:
    """1 つの資料の中で使う照らし。dropped: 休みなので手元の現況などから外した場所。"""

    def __init__(self, days, env=None, c=None):
        self.days, self.C, self.dropped = days, cfg(c), []
        self.season = season(days)
        self.rules = self._data_rules(c) + self._record_rules(env)

    def _data_rules(self, c):
        from . import page_tiers as PT
        out = []
        for s in PT._spots().values():
            if isinstance(s.get("closed"), dict):
                out.append({"kind": "closed", "name": s.get("name"), "prefecture": s.get("prefecture"), **s["closed"], "publisher": s["closed"].get("publisher") or s.get("name")})
        out += [{"kind": "closed", **x} for x in (PT.policy(c).get("closed_days") or {}).get("places") or []]
        return out + [{"kind": "open", **x} for x in self.C.get("places") or []]

    def _record_rules(self, env):
        """公式ページを読んで記録したもの(ask record の notice に「年末年始の開園: 」「年末年始の休園: 」と期間)。"""
        from . import observations as O
        out = []
        for sj in SUBJECTS:
            for r in O.read_records(sj, env, include_detail=True):
                m = re.match(self.C["record_re"], str(r.get("notice") or ""))
                if m and r.get("source_class") == "official":
                    out.append({"kind": "open" if m.group("open") else "closed", "name": r.get("name"), "prefecture": r.get("prefecture"), "part": r.get("part"),
                                "text": m.group("text").strip(), "url": r.get("url"), "publisher": r.get("publisher"), "checked_on": str(r.get("read_at") or "")[:10]})
        return out

    def _fresh(self, r):
        d = _day(r.get("checked_on"))
        return bool(d) and (self.days[0] - d).days <= self.C["check_days"]["value"]

    def _judge(self, r):
        """決まり 1 つ → closed / partial / open / None(どちらとも言えない)。"""
        from . import closures as K
        text = r.get("text") or ""
        ranges = [x for x in K.parse(text)["rules"] if x["kind"] == "range"]
        if r["kind"] == "open":
            return "open" if self._fresh(r) and all(any(K._in_range(d, x) for x in ranges) for d in self.days) else None
        got = [K.evaluate_rule(r, d)["closed"] for d in self.days]
        if r.get("facility") or r.get("open_note"):              # 園の中の施設だけの休み: 場所は休みにしない
            if not self._fresh(r):
                return None
            return "open" if r.get("open_note") or (ranges and all(x is False for x in got)) else None
        if all(x is True for x in got):
            return "closed"
        if any(x is True for x in got):
            return "partial"
        named = any(K._in_range(d, x) for d in self.season for x in ranges)      # 休みの決まりに、今度の年末年始の期間が書いてあるか
        return "open" if named and self._fresh(r) and all(x is False for x in got) else None

    def no_gate(self, name, prefecture=None):
        """門や開園時間のない場所(本人が示した場所だけ。本人の決定 2026-12-26)。"""
        return any(_same(x["name"], name) and not (prefecture and x.get("prefecture") and x["prefecture"] != prefecture) for x in (self.C.get("no_gate") or {}).get("places") or [])

    def status(self, name, prefecture=None, part=None):
        """→ {status, text, part, url, publisher}。part: 記録の場所の一部(自然観察園など)。"""
        hits = {}
        for r in self.rules:
            if not _same(r.get("name"), name) or (prefecture and r.get("prefecture") and r["prefecture"] != prefecture):
                continue
            if r.get("part") and not (part and r["part"] in part):
                continue                                       # 園の中の一部の休み・開園は、その一部の記録のときだけ
            j = self._judge(r)
            if j:
                hits.setdefault(j, r)
        for j in ("closed", "partial", "open"):                  # 食い違うときは、休みの記載を先に見る
            if j in hits:
                r = hits[j]
                return {"status": j, "text": r.get("open_note") if j == "open" and r.get("open_note") else r.get("text"),
                        "say": self.C["open_say"]["as_is" if r.get("open_note") or r.get("facility") else r["kind"]].format(text=r.get("open_note") or r.get("text")) if j == "open" else r.get("text"),
                        "part": r.get("part"), "url": r.get("url"), "publisher": r.get("publisher")}
        return {"status": "no_gate" if self.no_gate(name, prefecture) else "unconfirmed", "text": None, "say": None, "part": None, "url": None, "publisher": None}

    def closed(self, name, prefecture=None, part=None, picked=False):
        """対象の日が全部休みか。休みなら、外した場所として覚える(「注意」に書くため)。picked: 休みでなければ、資料に載っていた場所。"""
        s = self.status(name, prefecture, part)
        if s["status"] != "closed":
            return False
        row = next((x for x in self.dropped if x["name"] == name and x["part"] == s["part"]), None)
        if row is None:
            row = {"name": name, **s, "picked": False}
            self.dropped.append(row)
        row["picked"] = row["picked"] or picked
        return True

    def closed_record(self, r, picked=False):
        """記録(open_records の行)の場所・一部が、対象の日に全部休みか。"""
        return self.closed(r.get("_name") or r.get("name"), r.get("_pref") or r.get("prefecture"), r.get("part"), picked)


def of(F, cond, now, env=None, c=None):
    """資料 1 つに 1 つの Checker(年末年始の日が対象に無い・設定が無効なら None)。F(資料の事実の入れ物)に覚える。"""
    if not hasattr(F, "year_end"):
        from . import guide_brief as GB
        days = target_days({"dates": GB._dates_block(cond, now), "now": now.isoformat()}) if cfg(c).get("enabled") else []
        F.year_end = Checker(days, env, c) if days else None
    return F.year_end


def mark_facts(F, cands, ck):
    """休みの一部(自然観察園など)だけの現況の事実に印(closed_days)を付ける(今年の裏づけ・レーダー・おすすめに使わない)。段を決める前に呼ぶ。"""
    if ck is None:
        return
    pref = {r.get("name"): r.get("prefecture") for r in cands}
    for f in F.rows:
        part = (f.get("fields") or {}).get("part")
        if f.get("kind") == "current" and part and ck.closed(f.get("place"), pref.get(f.get("place")), part):
            f["closed_days"] = True


def no_gate_without_notice(F, cands, ck):
    """門や開園時間のない場所の候補のうち、通行止めなどのお知らせの事実がまだ無いもの(手元の現況から足した候補は、お知らせを引く前に候補に無かった)。"""
    if ck is None:
        return []
    have = {f.get("place") for f in F.rows if (f.get("fields") or {}).get("must_attach")}
    return [r for r in cands if r.get("name") not in have and ck.no_gate(r.get("name"), r.get("prefecture"))]


def _closed_text(x, C):
    return C["closed_part_text" if x["part"] else "closed_text"].format(name=x["name"], text=x["text"])


def add_block(doc, F, ck, c=None):
    """段を決めたあとに、資料の year_end の節を作り、休みの場所の事実(「注意」に印つきで書くため)と、開園を確かめた場所の事実を足す。"""
    if ck is None:
        return
    from . import observations as O
    from . import page_tiers as PT
    C, rows, seen = ck.C, [], set()
    cands = doc.get("candidates") or []
    keys = {O._key(r.get("name")) for r in cands}
    for x in ck.dropped:
        f = next((f for f in F.rows if f.get("place") == x["name"] and f.get("kind") in ("safety", "facility") and x["text"] in (f.get("content") or "")), None) \
            or F.add("safety", _closed_text(x, C), place=x["name"], source=x["publisher"], url=x["url"], source_class="official")
        # 「注意」に書くのは、休みで外した場所だけ(本人の決定 2026-12-26): 園の一部の休みは園が候補にあるとき、園全体の休みは休みでなければ資料に載っていたとき
        rows.append({**{k: v for k, v in x.items() if k != "picked"}, "fact": f["id"] if f else None,
                     "caution": O._key(x["name"]) in keys if x["part"] else x["picked"] or _would_show(doc, x["name"], PT, c)})
        if not x["part"]:
            seen.add(x["name"])
    shown = {x["name"] for x in (doc.get("page_tiers") or {}).get("shown") or []}
    known = [{"name": k["name"], "prefecture": k.get("prefecture"), "page_tier": "this_year"}          # 園の一部の記録だけの場所(候補には無い)も、答えに書けるので照らす
             for k in ((doc.get("current_status") or {}).get("open") or {}).get("known") or []]
    names = {r.get("name") for r in doc.get("candidates") or []}
    for r in [*(doc.get("candidates") or []), *(k for k in known if k["name"] not in names)]:
        n = r.get("name")
        closed = r.get("page_tier") == "hidden" and r.get("page_tier_why") == "closed"
        if n in seen or not (closed or r.get("page_tier") in ("this_year", "typical")):
            continue
        seen.add(n)
        s = ck.status(n, r.get("prefecture"))
        if closed and s["status"] != "closed":                    # 事実の文(「年末年始は休園(…)」)から休みと分かった場所
            s = {**s, "status": "closed", "text": r["closed"]["text"], "say": None}
        f = next((f for f in F.rows if s["text"] and f.get("place") == n and s["text"] in (f.get("content") or "")), None)
        if f is None and s["status"] in ("open", "partial"):
            f = F.add("facility", C[s["status"] + "_text"].format(name=n, text=s["say"]), place=n, source=s["publisher"], url=s["url"], source_class="official")
        rows.append({"name": n, **s, "fact": f["id"] if f else (r.get("closed") or {}).get("fact"), "shown": n in shown,
                     **({"caution": _would_show(doc, n, PT, c)} if s["status"] == "closed" else {}),
                     **({"notices": [f["id"] for f in F.rows if f.get("place") == n and f.get("kind") == "safety" and (f.get("fields") or {}).get("must_attach")]}
                        if s["status"] == "no_gate" else {})})
    doc["year_end"] = {"days": [d.isoformat() for d in ck.days], "places": rows}


def _would_show(doc, name, PT, c=None):
    """休みでなければ、ページのどれかの段に出ていた候補か(見頃を過ぎた場所などは、休みで外したのではない)。"""
    cands, facts = doc.get("candidates") or [], doc.get("facts") or []
    return any(PT.tier_of(r, facts, PT.first_day(doc), PT.policy(c), PT.facts_for(r, cands, facts), PT.last_day(doc), skip_closed=True)[0] in PT.TIERS
               for r in cands if r.get("name") == name)


def no_caution(brief):
    """休みだが「注意」に書かない場所の名前(おすすめにも地図にも出ず、休みで外したのでもない場所)。"""
    rows = [x for x in ((brief or {}).get("year_end") or {}).get("places") or [] if x["status"] == "closed"]
    return {x["name"] for x in rows if not x.get("caution", True)} - {x["name"] for x in rows if x.get("caution", True)}


def md_lines(doc, c=None):
    b, C = doc.get("year_end"), cfg(c)
    if not b:
        return []
    M, by = C["md"], {}
    for x in b["places"]:
        by.setdefault(x["status"], []).append(x)
    out = [M["heading"], "", M["lead"].format(days="・".join(_md(d) for d in b["days"]))]
    for k in ("closed", "partial", "open"):
        for x in by.get(k) or []:
            out.append(M["closed_quiet" if k == "closed" and not x.get("caution", True) else k].format(name=x["name"], text=x.get("say") or x["text"], fact=x["fact"] or "").replace("[]", ""))
    if by.get("no_gate"):
        out.append(M["no_gate"].format(names="・".join(x["name"] for x in by["no_gate"])))
        out += [M["no_gate_notice"].format(name=x["name"], facts="・".join(x["notices"])) for x in by["no_gate"] if x.get("notices")]
    un = by.get("unconfirmed") or []
    if un:
        first = [x["name"] for x in un if x.get("shown")]
        out.append(M["unconfirmed"].format(names="・".join(first + [x["name"] for x in un if x["name"] not in first])))
        out.append(M["how"])
    return out + [""]


def _md(iso):
    d = date.fromisoformat(iso)
    return f"{d.month}/{d.day}"


def status_in(brief, name):
    """答えの文の場所の名前 → 資料の節の行(園全体の行だけ。無ければ None)。"""
    rows = [x for x in ((brief or {}).get("year_end") or {}).get("places") or [] if not x.get("part")]
    return next((x for x in rows if x["name"] == name), None) or next((x for x in rows if _same(x["name"], name) or _same(name, x["name"])), None)


def note_for(brief, name, c=None):
    """場所に付ける文。開園を確かめた場所は ""。資料に無い場所(下書きの一般知識の場所など)は未確認。"""
    if not (brief or {}).get("year_end"):
        return ""
    C, x = cfg(c), status_in(brief, name)
    st = x["status"] if x else "no_gate" if any(_same(g["name"], name) for g in (C.get("no_gate") or {}).get("places") or []) else "unconfirmed"
    return "" if st in ("open", "no_gate") else C["notes"][st].format(text=x["text"] if x else "")


def add_notes(text, brief, c=None):
    """答えの場所の行(「注意」の見出しより前の「- **名前**」「1. **名前**」)の終わりに、開園を確かめられていないことを付ける。もう書いてあれば足さない。"""
    if not (brief or {}).get("year_end") or not text:
        return text
    C, out, caution = cfg(c), [], False
    for line in text.split("\n"):
        if line.lstrip().startswith("#"):
            caution = any(w in line for w in C["stop_headings"])
        m = None if caution else re.match(C["line_re"], line)
        note = note_for(brief, m.group("name").strip(), c) if m else ""
        out.append(line.rstrip() + ("" if line.rstrip().endswith("。") else "。") + note if note and note.rstrip("。") not in line else line)
    return "\n".join(out)


def without_notes(line, c=None):
    """付けた文を外した行(下書きの行と照らすとき)。"""
    return re.sub(cfg(c)["note_re"], "", line)


def errors(parsed, sents, brief, c, err):
    """照合: 対象の日が休みの場所・休みの一部の記録を、場所の行(おすすめ)に書いていないか。"""
    b = (brief or {}).get("year_end")
    if not b:
        return []
    C, out, caution = cfg(c), [], False
    facts = {f["id"]: f for f in brief.get("facts") or []}
    for ln, line in enumerate(parsed["body"], 1):
        if line.lstrip().startswith("#"):
            caution = any(w in line for w in C["stop_headings"])
        m = None if caution else re.match(C["line_re"], line)
        if not m:
            continue
        ss = [s for s in sents if s["line"] == ln]
        x = status_in(brief, m.group("name").strip())
        bad = x if x and x["status"] == "closed" else None
        for i in [i for s in ss for i in s["ids"]] if bad is None else []:
            f = facts.get(i) or {}
            if f.get("closed_days"):
                bad = next((y for y in b["places"] if y["name"] == f.get("place") and y.get("part")), None) or {"name": f.get("place"), "text": "", "fact": None}
        if bad:
            out.append(err(C["check"]["code"], ss[0] if ss else None, C["check"]["why"].format(name=bad["name"], text=bad["text"]),
                           C["check"]["fix"].format(name=bad["name"], fact=bad.get("fact") or "")))
    return out


def page_notices(brief, note_part, c=None):
    """ページの「注意」に足す文: 休みなので外した場所のうち、答えの「注意」に名前の無いもの(段の側で「注意」に書く場所は除く)。"""
    mine = {h["name"] for h in ((brief or {}).get("page_tiers") or {}).get("hidden") or [] if h.get("closed")}
    return [_closed_text(x, cfg(c)) for x in ((brief or {}).get("year_end") or {}).get("places") or []
            if x["status"] == "closed" and x.get("caution", True) and x["name"] not in mine and x["name"] not in (note_part or "")]


def more_note(brief, names, c=None):
    """「ほかに」の行に続ける文(開園を確かめられていない場所の名前)。"""
    un = [n for n in names if (brief or {}).get("year_end") and (status_in(brief, n) or {"status": "unconfirmed"})["status"] == "unconfirmed"]
    if not un:
        return ""
    return cfg(c)["more_note_all"] if len(un) == len(names) else cfg(c)["more_note"].format(names="、".join(un))
