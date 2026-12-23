"""開いた質問(「今週末のおすすめは?」)に、道具なしで自分でできる観察を 1 つ添える(本人の決定 2026-12-23)。

- 中身・時期・出典は data/ask/solo_watch.yaml。対象の日が時期(window)に入るものから、週ごとに順番に 1 つ選ぶ(同じ日なら同じもの)。
- 見つかることは約束しない。夜の森と磯は扱わない(観察会 event_picks をすすめる)。通信しない。"""
from datetime import date

from . import yamlcache
from .paths import DATA_FILES_DIR

DAYS_OF_WEEK = 7


def load():
    return yamlcache.load(DATA_FILES_DIR / "ask" / "solo_watch.yaml")


def pick(day, doc=None):
    """対象の最初の日 → 1 件か None。"""
    from . import guide_brief as GB
    doc = doc or load()
    rows = [x for x in doc["items"] if GB._covers(x["window"], [day.strftime("%m-%d")])]
    return rows[day.toordinal() // DAYS_OF_WEEK % len(rows)] if rows else None


def add(F, question, cond, now, c, doc=None):
    """資料の事実に足す。→ {name, fact_id} か None。"""
    from . import event_picks as EP
    doc = doc or load()
    if not doc.get("enabled") or cond.get("route") not in doc["routes"] or not EP.is_open(question, cond):
        return None
    ps = [p for p in cond.get("periods") or [] if p]
    x = pick(date.fromisoformat(ps[0][0][:10]) if ps else now.date(), doc)
    if x is None:
        return None
    f = F.add("other", doc["line"].format(**x), source=x["publisher"], url=x["url"], source_class="official")
    return {"name": x["name"], "fact_id": f["id"]} if f else None


def md_lines(brief, doc=None):
    r = brief.get("solo_watch")
    if not r:
        return []
    S = (doc or load())["section"]
    return [S["heading"], "", S["lead"], "", S["row"].format(**r), ""]


def errors(body, brief, doc=None):
    r = brief.get("solo_watch")
    if not r or r["name"] in body:
        return []
    K = (doc or load())["check"]
    return [{"code": "solo_watch_missing", "line": 0, "sentence": "", "detail": K["why"], "fix": K["fix"].format(**r)}]
