"""対象の日が、すすめる場所の行事(まつり)の始まりより前のとき、始まる日を場所の行に書く(2026-12-27 指示書 biyori-fixes 1-1)。

1/2・3 のページで寄ロウバイ園をすすめているのに、まつりが 1/16 からだと書いていなかったため。
- 行事は、名所カタログ(flowers.yaml など)・観察の名所(spots.yaml)・まつりの一覧(festivals.yaml)の、年つきの期間から読む。推測しない・通信しない。
- 何日先の行事まで書くか・1 か所に何件までかは guide_mode.yaml の page_tiers.event_starts(仮の値)。
- 書くのは行事の名前と始まる日だけ。始まる前に入れるか・入園料がいるかは書かない(根拠になる記載が無い)。
- もう始まっている行事・終わった行事では何もしない(開催中の書き方は今までのまま)。
資料の節 event_starts を、答えの行(add_notes)・ページが足す場所(note_for)・ビヨリコンシェルが読む。"""
import re
from datetime import date


def cfg(c=None):
    from . import page_tiers as PT
    return PT.policy(c).get("event_starts") or {}


def _day(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _events(r, day):
    """候補 r の場所の、年つきの行事 → [{name, start, end, kind, publisher, url, source_class}]。"""
    from . import festivals as FE
    from . import guide_brief as GB
    from . import observations as O
    from . import page_tiers as PT
    pid = str(r.get("place_id") or "").split(":", 1)[-1]
    rows = list((PT._spots().get(pid) or {}).get("events") or []) + O._events_from_catalog(PT.catalog_entry(r) or {})
    rows += [{**f, "kind": None} for f in (FE.for_spot(pid, day, subject=r.get("subject")) if pid else [])]
    return GB._one_per_event([e for e in rows if e.get("name") and _day(e.get("start")) and _day(e.get("end"))])


def upcoming(r, day, c=None):
    """対象の最初の日 day より後に始まる行事(始まりが lead_days 日以内)。早い順に max_per_place 件まで。"""
    from . import page_tiers as PT
    C = cfg(c)
    out = [e for e in _events(r, day) if 0 < (_day(e["start"]) - day).days <= C["lead_days"]["value"]
           and not (r.get("subject") == "birds" and e.get("kind") in PT.flower_names())]       # 野鳥の場所の行に、花の行事を書かない
    return sorted(out, key=lambda e: str(e["start"]))[: C["max_per_place"]["value"]]


def note(e, c=None):
    s, one = _day(e["start"]), str(e["start"])[:10] == str(e["end"])[:10]
    return cfg(c)["note_one_day" if one else "note"].format(event=e["name"], m=s.month, d=s.day)


def add_block(doc, F, c=None):
    """段を決めたあとに、資料の event_starts の節を作る(ページのどれかの段に出る場所だけ)。行事の事実が無ければ足す(出典に出せるように)。"""
    from . import page_tiers as PT
    if not cfg(c).get("enabled"):
        return
    day, rows, seen = PT.first_day(doc), [], set()
    for r in doc.get("candidates") or []:
        if r.get("page_tier") not in PT.TIERS:
            continue
        for e in upcoming(r, day, c):
            key = (r.get("name"), e["name"], str(e["start"])[:10])
            if key in seen:
                continue
            seen.add(key)
            f = next((f for f in F.rows if f.get("kind") == "event" and f.get("place") == r["name"] and e["name"] in (f.get("content") or "")), None) \
                or F.add("event", f"{r['name']}: {e['name']}・{e['start']}・{e['end']}", place=r["name"], source=e.get("publisher"), url=e.get("url"), source_class=e.get("source_class"))
            rows.append({"name": r["name"], "event": e["name"], "start": str(e["start"])[:10], "end": str(e["end"])[:10], "text": note(e, c), "fact": f["id"] if f else None})
    if rows:
        doc["event_starts"] = rows


def rows_for(brief, name):
    from . import year_end_open as YE
    rows = (brief or {}).get("event_starts") or []
    return [x for x in rows if x["name"] == name] or [x for x in rows if YE._same(x["name"], name) or YE._same(name, x["name"])]


def _said(line, x):
    """その行に、行事の始まる日がもう書いてあるか。"""
    s = _day(x["start"])
    return bool(re.search(rf"(?<!\d){s.month}(?:月{s.day}日|/{s.day}(?!\d))", line))


def note_for(brief, name, line=""):
    """場所に付ける文(無ければ "")。line: もう書いてある文(始まる日があれば足さない)。"""
    return "".join(x["text"] for x in rows_for(brief, name) if not _said(line, x))


def add_notes(text, brief, c=None):
    """答えの場所の行(「注意」の見出しより前)の終わりに、行事の始まる日を付ける → (文, 付けた事実の id)。"""
    if not (brief or {}).get("event_starts") or not text:
        return text, []
    from . import year_end_open as YE
    Y, out, ids, caution = YE.cfg(c), [], [], False
    for line in text.split("\n"):
        if line.lstrip().startswith("#"):
            caution = any(w in line for w in Y["stop_headings"])
        m = None if caution else re.match(Y["line_re"], line)
        add = [x for x in rows_for(brief, m.group("name").strip()) if not _said(line, x)] if m else []
        if add:
            line = line.rstrip() + ("" if line.rstrip().endswith("。") else "。") + "".join(x["text"] for x in add)
            ids += [x["fact"] for x in add if x.get("fact") and x["fact"] not in ids]
        out.append(line)
    return "\n".join(out), ids


def without_notes(line, brief):
    """付けた文を外した行(下書きの行と照らすとき)。"""
    for x in (brief or {}).get("event_starts") or []:
        line = line.rstrip()
        if line.endswith(x["text"]):
            line = line[: -len(x["text"])]
    return line


def md_lines(doc, c=None):
    rows = doc.get("event_starts") or []
    if not rows:
        return []
    M = cfg(c)["md"]
    return [M["heading"], "", M["lead"]] + [M["row"].format(name=x["name"], text=x["text"], fact=x["fact"] or "").replace("[]", "") for x in rows] + [""]
