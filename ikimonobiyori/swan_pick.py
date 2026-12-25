"""[仮] 開いた質問(「今週末のおすすめは?」)に、近場の冬の白鳥を「おすすめに入れる候補」として 1 件だけ出す(指示書 followup-20261226 第4部。2026-12-26)。

- 新しい事実は作らない。資料にある今年の現況のうち、公式の・日付のある・1 羽以上の白鳥の数だけ。場所ごとにいちばん新しい記録で決める(新しい記録が 0 羽なら出さない)。
- 照合では強制しない(書くかどうかは答える側が決める)。日付と「その後の数は確かめていません」を添えて書く決まりだけを資料に書く。
- 時期は冬鳥の名所カタログ(承認済み)の例年の時期。数・語・文は data/ask/guide_mode.yaml の swan_pick。通信しない。外すときは enabled: false。"""
import re
import unicodedata
from datetime import date


def cfg(c=None):
    if c is None:
        from . import guide_brief as GB
        c = GB.cfg()
    return c.get("swan_pick") or {}


def in_season(day):
    """冬の渡り鳥の時期か: 冬鳥の名所カタログの承認済みの名所の、例年の時期のどれかに入る日。"""
    from . import page_tiers as PT
    return any(PT._in_window(e.get("typical_window") or {}, day) for e in PT._catalog("wintering_birds").values() if e.get("status") == "approved")


def count(text, C):
    """「白鳥の飛来数 278羽」「5,395羽」→ 書いてある数のうちいちばん大きいもの。無ければ None。"""
    got = [int(x.replace(",", "")) for x in re.findall(C["count_re"], unicodedata.normalize("NFKC", str(text or "")))]
    return max(got) if got else None


def pick(facts, cands, days, today, C, near_km):
    """→ {name, fact, date, count, text, distance_text, where} か None。近場の、いちばん新しい記録の場所(同じ日なら近いほう)。"""
    if not days or not any(in_season(d) for d in days):
        return None
    newest = {}
    for f in facts:
        state = str((f.get("fields") or {}).get("state") or "")
        if f.get("kind") != "current" or f.get("source_class") != "official" or not f.get("observed") or not state:
            continue
        if not any(w in state or w in str(f.get("record_kind") or "") for w in C["words"]):      # 場所の名前の「白鳥」では当てない
            continue
        old = newest.get(f.get("place"))
        if old is None or str(f["observed"])[:10] > str(old["observed"])[:10]:
            newest[f.get("place")] = f
    rows = []
    for place, f in newest.items():
        r = next((x for x in cands if x.get("name") == place and x.get("subject") == "birds"), None)
        d = date.fromisoformat(str(f["observed"])[:10])
        n = count(f["fields"]["state"], C)
        if r is None or r.get("distance_km") is None or r["distance_km"] > near_km or not 0 <= (today - d).days <= C["recent_days"]["value"] or not n or n < C["min_count"]["value"]:
            continue
        rows.append((-d.toordinal(), r["distance_km"], place, {"name": place, "fact": f["id"], "date": d.isoformat(), "count": n, "text": f["fields"]["state"],
                                                               "distance_text": r.get("distance_text") or "", "where": "".join(x for x in (r.get("prefecture"), r.get("city")) if x)}))
    return min(rows, key=lambda x: x[:3])[3] if rows else None


def find(question, cond, facts, cands, now, c):
    from . import answer_plan as AP
    from . import event_picks as EP
    C = cfg(c)
    if not C.get("enabled") or cond.get("route") not in C["routes"] or not EP.is_open(question, cond):
        return None
    days = [date.fromisoformat(x[:10]) for p in cond.get("periods") or [] for x in p]
    return pick(facts, cands, days, now.date() if hasattr(now, "date") else now, C, AP.load_policy()["aims"]["near_max_km"])


def md_lines(doc, c=None):
    r = doc.get("swan_pick")
    if not r:
        return []
    S = cfg(c)["section"]
    d = date.fromisoformat(r["date"])
    return [S["heading"], "", S["lead"], "", S["row"].format(**{**r, "m": d.month, "d": d.day}), ""]
