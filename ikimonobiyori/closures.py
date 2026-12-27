"""休園日・休館日の規則の原文を読み、対象の日が休みかをコードで照らす(段階35。通信しない・決定論)。

読める書き方:
  - 「毎月第1・3月曜」「第2・第4火曜日」(第N X曜。毎月は省略可)
  - 「毎週月曜」「月曜日」(毎週 X曜)
  - 「(祝日の場合は翌日)」「(祝日の場合は翌平日)」: 規則の日が祝日なら、その日は開いていて、翌日(祝日・休日でない最初の日)が休み
  - 「(祝日の場合は開園)」: 規則の日が祝日なら開いている(振替なし)
  - 「当面の間休止」「当面の間、閉苑」: 終わりの日の無い休み。再開が分かるまで、どの日も休み(2026-12-27)
  - 「12月29日～1月3日」「12/29〜1/3」「12月28日から1月4日」「12月26日～31日」(年をまたいでよい)。「2026年12月28日～2027年1月4日」のように年があれば、その年だけ
月で変わる曜日の決まりは、原文 text とは別に monthly に書く(evaluate_rule。書いていない月は「分からない」)。
読めない規則(「年末年始」「臨時休園あり」など)は、照らせないものとして原文を添える(推測しない)。
祝日は内閣府の「国民の祝日」の規則(固定日・ハッピーマンデー・春分/秋分の近似式・振替休日・国民の休日)で計算する。"""
import re
import unicodedata
from datetime import date, timedelta

WEEKDAYS = "月火水木金土日"
KANJI = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}


def _nth_weekday(y, m, wd, n):
    """y 年 m 月の第 n の曜日 wd(0=月)。なければ None。"""
    d = date(y, m, 1)
    d += timedelta(days=(wd - d.weekday()) % 7)
    d += timedelta(weeks=n - 1)
    return d if d.month == m else None


def _equinox(y, base):
    return int(base + 0.242194 * (y - 1980)) - int((y - 1980) / 4)


def _base_holidays(y):
    """その年の国民の祝日(振替・国民の休日の前)。→ {date: 名前}。1980〜2099 年を想定。"""
    h = {date(y, 1, 1): "元日", _nth_weekday(y, 1, 0, 2): "成人の日", date(y, 2, 11): "建国記念の日",
         date(y, 2, 23): "天皇誕生日", date(y, 3, _equinox(y, 20.8431)): "春分の日", date(y, 4, 29): "昭和の日",
         date(y, 5, 3): "憲法記念日", date(y, 5, 4): "みどりの日", date(y, 5, 5): "こどもの日",
         _nth_weekday(y, 7, 0, 3): "海の日", date(y, 8, 11): "山の日", _nth_weekday(y, 9, 0, 3): "敬老の日",
         date(y, 9, _equinox(y, 23.2488)): "秋分の日", _nth_weekday(y, 10, 0, 2): "スポーツの日",
         date(y, 11, 3): "文化の日", date(y, 11, 23): "勤労感謝の日"}
    return h


def holidays(y):
    """→ {date: 名前}(振替休日・国民の休日を含む)。"""
    h = dict(_base_holidays(y))
    for d in sorted(list(h)):                          # 振替休日: 日曜の祝日 → 次の祝日でない日
        if d.weekday() == 6:
            x = d + timedelta(days=1)
            while x in h:
                x += timedelta(days=1)
            h[x] = "振替休日"
    for d in sorted(list(h)):                          # 国民の休日: 祝日にはさまれた平日
        x = d + timedelta(days=2)
        mid = d + timedelta(days=1)
        if x in h and mid not in h and mid.weekday() != 6:
            h[mid] = "国民の休日"
    return h


def is_holiday(d):
    return d in holidays(d.year)


def _n(s):
    return unicodedata.normalize("NFKC", s or "").replace("〜", "~").replace("～", "~")


def _nums(s):
    out = []
    for x in re.split(r"[・,、第]", s):
        x = x.strip()
        if not x:
            continue
        if x.isdigit():
            out.append(int(x))
        elif x in KANJI:
            out.append(KANJI[x])
    return out


def parse(text):
    """原文 → {facility, rules: [...], unread: [読めなかった部分]}。"""
    t = _n(text)
    m = re.match(r"^\s*([^、。:()]+?)は(?=.*(曜|月\d|/))", t)
    facility = m.group(1).strip() if m else None
    rules = []
    shift = "next_day" if re.search(r"祝(日|休日)[^)]*の場合は(その)?翌(日|平日)", t) else \
            "open" if re.search(r"祝(日|休日)[^)]*の場合は(開園|開館|営業)", t) else None
    for mm in re.finditer(r"(毎月)?第((?:\d|[一二三四五])(?:\s*[・,、]\s*第?(?:\d|[一二三四五]))*)\s*([月火水木金土日])曜", t):
        rules.append({"kind": "nth_weekday", "nth": _nums(mm.group(2)), "weekday": WEEKDAYS.index(mm.group(3)), "holiday": shift})
    t2 = re.sub(r"(毎月)?第((?:\d|[一二三四五])(?:\s*[・,、]\s*第?(?:\d|[一二三四五]))*)\s*([月火水木金土日])曜", " ", t)
    for mm in re.finditer(r"(毎週)\s*([月火水木金土日])曜", t2):
        rules.append({"kind": "weekly", "weekday": WEEKDAYS.index(mm.group(2)), "holiday": shift})
    for mm in re.finditer(r"(?:(\d{4})年)?(\d{1,2})月(\d{1,2})日?\s*(?:~|から|\-)\s*(?:翌年|(\d{4})年)?(?:(\d{1,2})月)?(\d{1,2})日", t):
        rules.append({"kind": "range", "start": (int(mm.group(2)), int(mm.group(3))), "end": (int(mm.group(5) or mm.group(2)), int(mm.group(6))),
                      "year": int(mm.group(1)) if mm.group(1) else None})      # 2026-12-26: 「から」・終わりの月の省略(「12月26日～31日」)・年つき(その年だけ)
    for mm in re.finditer(r"(?<![\d/])(\d{1,2})/(\d{1,2})\s*[~\-]\s*(\d{1,2})/(\d{1,2})(?![\d/])", t):
        rules.append({"kind": "range", "start": (int(mm.group(1)), int(mm.group(2))), "end": (int(mm.group(3)), int(mm.group(4)))})
    if re.search(r"当面の間[、,]?\s*(?:休止|休園|休苑|休館|休業|閉園|閉苑|閉鎖)", t):
        rules.append({"kind": "suspended"})
    unread = [w for w in ("年末年始", "臨時", "不定休", "点検", "天候", "祝日の翌日") if w in t]
    return {"facility": facility, "rules": rules, "unread": unread}


def _in_range(d, r):
    if r.get("year"):                                    # 年の書いてある期間は、その年だけ
        s = date(r["year"], *r["start"])
        e = date(r["year"] + (r["end"] < r["start"]), *r["end"])
        return s <= d <= e
    s = date(d.year, *r["start"])
    e = date(d.year, *r["end"])
    if e < s:                                          # 年をまたぐ(12/29〜1/3)
        return d >= s or d <= e
    return s <= d <= e


def _next_open_day(d):
    x = d + timedelta(days=1)
    while is_holiday(x):
        x += timedelta(days=1)
    return x


def _weekday_rule_days(d, r, only_months=None):
    """対象の日 d の前後で、規則が休みにする日の集合(祝日の扱いを含む)。only_months: 決まりのある月(その月の曜日だけを数える。振り替えは次の月にかかってもよい)。"""
    out = set()
    months = {(d.year, d.month)}
    prev = d - timedelta(days=7)
    months.add((prev.year, prev.month))
    for y, m in months:
        if r["kind"] == "nth_weekday":
            days = [x for x in (_nth_weekday(y, m, r["weekday"], n) for n in r["nth"]) if x]
        else:
            first = date(y, m, 1)
            first += timedelta(days=(r["weekday"] - first.weekday()) % 7)
            days = [first + timedelta(weeks=k) for k in range(6) if (first + timedelta(weeks=k)).month == m]
        for x in days:
            if only_months is not None and x.month not in only_months:
                continue
            if is_holiday(x) and r["holiday"] == "next_day":
                out.add(_next_open_day(x))
            elif is_holiday(x) and r["holiday"] == "open":
                continue
            else:
                out.add(x)
    return out


def evaluate(text, d):
    """→ {date, closed: True/False/None, facility, text, read: bool, reason}。
    closed=None は照らせない(規則が読めない・読めない部分がかかりうる)。"""
    p = parse(text)
    res = {"date": d.isoformat(), "facility": p["facility"], "text": text, "read": bool(p["rules"]), "closed": None, "reason": None,
           "holiday": holidays(d.year).get(d)}
    if not p["rules"]:
        res["reason"] = "unread"
        return res
    for r in p["rules"]:
        if r["kind"] == "suspended":
            res.update(closed=True, reason="suspended")
            return res
        if r["kind"] == "range" and _in_range(d, r):
            res.update(closed=True, reason="range")
            return res
        if r["kind"] in ("nth_weekday", "weekly") and d in _weekday_rule_days(d, r):
            res.update(closed=True, reason=r["kind"] + ("_shifted" if d.weekday() != r["weekday"] else ""))
            return res
    if p["unread"] and (d.month in (12, 1) or "年末年始" not in p["unread"]):
        res["reason"] = "unread_part"
        return res
    res.update(closed=False, reason="no_rule_applies")
    return res


def evaluate_rule(cl, d):
    """休園日の決まり(名所の一覧の closed:)を対象の日と照らす。→ evaluate と同じ形(text は当てはまった決まりの原文)。
    monthly(月で変わる曜日の決まり。2026-12-27): [{label: 12〜2月, months: [12, 1, 2], text: "毎週水曜日(祝日の場合は翌日)"}, {label, months, text: 無休}]。
    monthly が無ければ evaluate(text) のまま。どの決まりにも無い月は、無休とみなさず closed=None(分からない)。"""
    ev = evaluate(cl.get("text") or "", d)
    rows = cl.get("monthly") or []
    if not rows or ev["closed"] is True:
        return ev
    for m in rows:
        for r in parse(m["text"])["rules"]:
            if r["kind"] in ("nth_weekday", "weekly") and d in _weekday_rule_days(d, r, set(m["months"])):
                return {**ev, "closed": True, "read": True, "text": monthly_text(m), "reason": "monthly" + ("_shifted" if d.weekday() != r["weekday"] else "")}
    now = next((m for m in rows if d.month in m["months"]), None)
    if now is None:
        return {**ev, "closed": None, "text": describe(cl), "reason": "month_not_written"}
    if ALWAYS_OPEN not in _n(now["text"]) and not parse(now["text"])["rules"]:
        return {**ev, "closed": None, "text": describe(cl), "reason": "unread"}
    return {**ev, "text": describe(cl)}


ALWAYS_OPEN = "無休"


def monthly_text(m):
    return f"{m['label']}の{m['text']}"


def describe(cl):
    """休園日の決まりの全部を 1 つの文に(「12〜2月の毎週水曜日(祝日の場合は翌日)、2026年12月28日～2027年1月4日(3〜6月・9〜11月は無休)」)。monthly が無ければ text のまま。"""
    rows = cl.get("monthly") or []
    if not rows:
        return cl.get("text") or ""
    shut = [monthly_text(m) for m in rows if ALWAYS_OPEN not in m["text"]]
    free = [f"{m['label']}は{ALWAYS_OPEN}" for m in rows if ALWAYS_OPEN in m["text"]]
    return "、".join(shut + ([cl["text"]] if cl.get("text") else [])) + (f"({'、'.join(free)})" if free else "")


def line(ev, open_note=None):
    """照らした結果 → 答えにそのまま使える 1 文。"""
    d = date.fromisoformat(ev["date"])
    md = f"{d.month}/{d.day}({WEEKDAYS[d.weekday()]}{'・' + ev['holiday'] if ev.get('holiday') else ''})"
    who = ev.get("facility") or "この施設"
    if ev["closed"] is True:
        return f"{md}は{who}が休みです" + (f"({open_note})" if open_note else "") + "。"
    if ev["closed"] is False:
        return f"{md}は{who}の休みの日ではありません(休みの規則: 「{ev['text']}」)。"
    return f"{md}が休みかは規則から読めません(原文: 「{ev['text']}」)。"
