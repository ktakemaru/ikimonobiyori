"""一発コマンド `ask answer`(段階63a 第1部。段階63 第2部の作り直し)。通信しない。

質問の文 → 意図・対象・地域・出発地・日付を決め、記録から材料(facts)・計画・骨組みを作り、検査とフォールバックを通して、
**必ず空でない答えの本文**を返す。状態は PASS(必須の検査に合格)/ DEGRADED(一部の候補・主張を外した、未確認を明記した)/
BLOCKED(危険な案内を外した)。

フォールバックの順(上から試し、最初に出せたものを答えにする。data/ask/plan.yaml の answer_run):
  1 整えた文章(書き手が整えた文章を渡したときだけ。骨組みとの事実の一致と、必須の検査に合格)
  2 コードが作った骨組みの文章
  3 部分回答(問題のある候補・主張を外した骨組み)
  4 最低限の答え(確認できた範囲・確認できなかったこと・確認の方法。事実は facts の値だけ)
事実(日付・数値・場所名・出典)はコードが作り、コードが照合する。フォールバックでも一般知識から事実を作らない。
読み直しが要るページ(有効期間を過ぎた現況のページ。最大 3)は答えの本文には書かず、結果の refresh_pages に出す(読むのはエージェントの道具)。"""
import json
import re
import unicodedata
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from . import answer_plan as AP
from . import ask_verify as V
from . import offers as OF
from . import origins
from . import sources as S
from . import species_alias as SA
from .paths import data_path

STATUS_PASS, STATUS_DEGRADED, STATUS_BLOCKED = "PASS", "DEGRADED", "BLOCKED"
NL = "\n"
def _stages():
    from . import answer_gates as AG                     # 段階63a 第6部: フォールバックの順は答えの仕様から
    return {i + 1: name for i, name in enumerate(AG.contract()["fallback"])}


STAGES = _stages()


def cfg(policy=None):
    return (policy or AP.load_policy())["answer_run"]


# ---- 質問の文 → 条件 ----

def _weekend_of(d):
    sat = d + timedelta(days=(5 - d.weekday()) % 7)
    return [sat, sat + timedelta(days=1)]


_MONTH_WEEKEND = re.compile(r"(?<![\d今来先])(\d{1,2})\s*月\s*(?:の)?\s*(上旬|中旬|下旬|初め|はじめ|末)?\s*(?:の|ごろの|頃の)?\s*(?:週末|土日|土曜|日曜)")
_NEXT_MONTH_WEEKEND = re.compile(r"来月()\s*(?:の)?\s*(上旬|中旬|下旬|初め|はじめ|末)?\s*(?:の|ごろの|頃の)?\s*(?:週末|土日|土曜|日曜)")
_PART_DAY = {None: "mid", "上旬": "early", "初め": "early", "はじめ": "early", "中旬": "mid", "下旬": "late", "末": "late"}


def month_weekend(q, today):
    """「2月の週末」「2月中旬の週末」→ その月(過ぎていれば来年)の、旬のまん中に近い週末 [土, 日]。なければ None。
    旬のまん中の日は data/ask/plan.yaml の dates_default.month_part_days(上旬・中旬・下旬)。"""
    q = unicodedata.normalize("NFKC", q or "")
    m = _MONTH_WEEKEND.search(q) or _NEXT_MONTH_WEEKEND.search(q)
    if not m:
        return None
    mo = int(m.group(1)) if m.re is _MONTH_WEEKEND else today.month % 12 + 1
    if not 1 <= mo <= 12:
        return None
    day = AP.load_policy()["dates_default"]["month_part_days"][_PART_DAY.get(m.group(2), "mid")]
    y = today.year
    if (mo, day) < (today.month, today.day):
        y += 1
    mid = date(y, mo, day)
    sat = mid + timedelta(days=(5 - mid.weekday()) % 7)
    prev = sat - timedelta(days=7)
    if (mid - prev).days < (sat - mid).days and prev.month == mo and prev >= today:
        sat = prev
    return [sat, sat + timedelta(days=1)]


def year_end(q, now):
    """「年末年始」→ その期間の日の一覧(12/28〜1/4。data/ask/plan.yaml の dates_default.year_end)。語が無ければ None。
    期間の前(1/5 以降)に聞かれたら次の暮れ。期間の中なら、答える時刻の境目(today_cutoff)から数えて残りの日だけ。"""
    c = AP.load_policy()["dates_default"]["year_end"]
    if not any(w in (q or "") for w in c["words"]):
        return None
    first = AP.counting_from(now).date()
    (sm, sd), (em, ed) = ([int(x) for x in c[k].split("-")] for k in ("start", "end"))
    y = first.year - 1 if (first.month, first.day) <= (em, ed) else first.year      # 1/1〜1/4 は、前の年の暮れから続く期間の中
    d, end = max(date(y, sm, sd), first), date(y + 1, em, ed)
    return [d + timedelta(days=i) for i in range((end - d).days + 1)]


_DAY = r"(\d{1,2})\s*(?:/|月)\s*(\d{1,2})\s*日?"
_WD = r"(?:\s*[(（][月火水木金土日](?:[・、]?祝)?[)）])?"
_MORE_DAY = re.compile(r"\s*(〜|～|~|-|−|–|から|・|、|,|，|と)\s*(?:(\d{1,2})\s*(?:/|月)\s*)?(\d{1,2})(?![\d/月.])\s*(日(?!間))?"
                       r"(?!\s*(?:日間|か所|カ所|ヶ所|箇所|か月|時|人|件|つ|km|分|泊|歳|名|種|羽|位|選|番|座|階|円|本|匹|頭|代|年|回|組|度|%|パーセント))" + _WD)
_RANGE_MARKS = ("〜", "～", "~", "-", "−", "–", "から")


def explicit_days(q, today):
    """[仮] 2026-12-27: 質問の文の、2 日以上の日付(「1/16・17の週末」「1/9〜11の連休」「1月16日と17日」)→ 期間の一覧。1 日だけなら None。
    「1/16の週末」のように土日の日付に「週末」が付いた文は、その週末(その日から)。続いた日は 1 つの期間、離れた日(「1/16・1/23」)は別の期間。
    「今週末」「来週末」「今日」「明日」のある文は、その語で読む(None)。読めない・長すぎる(plan.yaml の explicit_days.max_days)ものは None(今までの読み方)。"""
    if any(w in q for w in ("今週末", "来週末", "明後日", "明日", "今日")):
        return None
    m = re.search(r"(?<![\d/])" + _DAY + _WD, q)
    if not m:
        return None

    def day(mo, d, base):
        try:
            x = date(base.year, mo, d)
            return date(base.year + 1, mo, d) if x < base - timedelta(days=60) else x      # 年のない日付は、近い先の日(下の 1 日だけの読み方と同じ)
        except ValueError:
            return None
    first = day(int(m.group(1)), int(m.group(2)), today)
    if first is None:
        return None
    days, pos = [first], m.end()
    top = AP.load_policy()["dates_default"]["explicit_days"]["max_days"]["value"]
    while True:
        n = _MORE_DAY.match(q, pos)
        if not n:
            break
        last = days[-1]
        nx = day(int(n.group(2) or last.month), int(n.group(3)), last)
        if nx is None or nx <= last or (nx - first).days >= 60:
            break
        if n.group(1) in _RANGE_MARKS:
            if (nx - last).days >= top:
                return None
            days += [last + timedelta(days=i) for i in range(1, (nx - last).days + 1)]
        else:
            days.append(nx)
        pos = n.end()
    if len(days) == 1:
        if "週末" in q and first.weekday() >= 5:
            return [[first + timedelta(days=i) for i in range(7 - first.weekday())]]
        return None
    out = [[days[0]]]
    for x in days[1:]:
        if (x - out[-1][-1]).days == 1:
            out[-1].append(x)
        else:
            out.append([x])
    return out


def resolve_dates(question, now):
    """質問の文 → (期間の一覧 [[date, ...], ...], 日付の指定がなかったか)。期間が 2 つの質問(「今週末と来週末」)は 2 つ。"""
    got = resolve_dates_info(question, now)
    return got["periods"], got["defaulted"]


def resolve_dates_info(question, now):
    """resolve_dates の中身 → {periods, defaulted, weekend_over}。
    指示書 conversation-fixes-20261129 の返事 7: 「今週末」(「週末」だけも同じ)と言われた質問も、答える時刻が境目(data/ask/plan.yaml の
    dates_default.today_cutoff)以降なら今日を外す(土曜の夜は日曜だけ、日曜の夜は次の週末)。「今日」「明日」と言われた質問は変えない。
    返事 6: 境目のために今週末が終わって次の週末で答えるとき weekend_over=True(答えの最初の文を ask verify が置く)。"""
    q = question or ""
    today = now.date()
    wk1 = S.next_weekend(now)
    wk2 = [wk1[-1] + timedelta(days=6), wk1[-1] + timedelta(days=7)]
    wk1c = S.next_weekend(AP.counting_from(now))         # 境目より後なら明日から数えた今週末
    over = wk1c[0] > wk1[-1]                            # 今週末がもう終わり、次の週末になった(日曜の境目より後)

    def out(periods, defaulted, rolled=False):
        return {"periods": periods, "defaulted": defaulted, "weekend_over": bool(rolled and over)}
    if "今週末" in q and "来週末" in q:
        return out([wk1c, wk2] if wk1c != wk2 else [wk2], False, rolled=True)
    ye = year_end(q, now)                                # 2026-12-16: 「年末年始」は 12/28〜1/4(今週末ではない)
    if ye:
        return out([ye], False)
    ex = explicit_days(q, today)                         # [仮] 2026-12-27: 日付を挙げた質問は「週末」の語より日付を先に(「1/16・17の週末」が今週末の答えになっていた)
    if ex:
        return out(ex, False)
    mw = month_weekend(q, today)                         # 段階85 第3部: 「2月の週末」「2月中旬の週末」は、その月の週末(今週末ではない)
    if mw:
        return out([mw], False)
    for word, ds in (("明後日", [today + timedelta(days=2)]), ("明日", [today + timedelta(days=1)]), ("今日", [today]),
                     ("来週末", wk2), ("今週末", wk1c), ("来週", _weekend_of(today + timedelta(days=7))), ("週末", wk1c), ("今週", wk1)):
        if word in q:                                    # 「週末」だけの質問も今週末と同じ(「今週」は週の話なので変えない)
            return out([ds], False, rolled=(word in ("今週末", "週末")))
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", q)
    md = re.search(r"(?<!\d)(\d{1,2})\s*(?:/|月)\s*(\d{1,2})\s*日?", q)
    if m or md:
        y, mo, d = (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else (today.year, int(md.group(1)), int(md.group(2)))
        try:
            got = date(y, mo, d)
        except ValueError:
            got = None
        if got is not None:
            if not m and got < today - timedelta(days=60):          # 年のない日付は、近い先の日
                got = date(y + 1, mo, d)
            return out([[got]], False)
    dp = AP.default_periods(q, now)
    return out(dp["periods"] or [wk1], True, rolled=True)


def _theme_words():
    from . import guide
    pol = guide.load_policy()
    return pol["words"], (pol.get("wildflower") or {}).get("words") or []


def resolve_topics(question, policy=None):
    """質問の文 → (ask の対象の一覧, ガイド型のテーマの語, 野草の質問か)。語はガイドの言葉の表から(長い語から)。"""
    c = cfg(policy)
    words, wild = _theme_words()
    q = question or ""
    if any(w in q for w in wild):
        return [], None, True
    subjects, guide_word = [], None
    rest = q
    for w in sorted(words, key=len, reverse=True):
        if not any(not SA.in_place_name(rest, m.start(), m.end()) for m in re.finditer(re.escape(w), rest)):    # 「藤沢」の藤は数えない
            continue
        rest = re.sub(re.escape(w), lambda m: m.group(0) if SA.in_place_name(m.string, m.start(), m.end()) else " ", rest)
        v = words[w]
        themes = (v.get("themes") if isinstance(v, dict) else v) or []
        for t in themes:
            sj = c["subject_by_theme"].get(t)
            if sj and sj not in subjects:
                subjects.append(sj)
            if t in c["guide_only_themes"] and guide_word is None:
                guide_word = w
    order = ["autumn_leaves", "flowers", "birds"]
    return sorted(subjects, key=order.index), guide_word, False


def resolve_region(question):
    """質問の文 → 地域の呼び名(地域の辞書 data/regions.yaml の名前・別名。複数は「か」で 1 つの地域)。出発地(「○○から」)の語は除く。"""
    q = question or ""
    hits = []
    taken = []
    names = []
    for r in S.load_regions()["regions"]:
        names += [(n, r["name"]) for n in [r["name"], *(r.get("aliases") or [])]]
    for n, name in sorted(names, key=lambda x: -len(x[0])):
        for m in re.finditer(re.escape(n), q):
            span = (m.start(), m.end())
            if any(a < span[1] and span[0] < b for a, b in taken):
                continue
            if origins.is_origin_at(q, span[0], span[1]):                         # 出発地(「○○から」「○○出発」「出発地は○○」など)
                continue
            taken.append(span)
            if name not in [h[1] for h in hits]:
                hits.append((span[0], name, n))
    hits.sort()
    if not hits:
        return None
    return "か".join(h[2] for h in hits) if len(hits) > 1 else hits[0][2]


def resolve_refine(question, policy=None):
    words = (policy or AP.load_policy())["refine"]["words"]
    return next((k for k in sorted(words, key=len, reverse=True) if k in (question or "")), None)


def resolve(question, now, policy=None, origin=None):
    """質問の文 → 答えの条件(経路・対象・地域・出発地・期間など)。origin: 引数の出発地(ask brief --origin。省くと質問の文から)。"""
    from . import areas as AR
    from . import intent
    kind = intent.classify(question)
    subjects, guide_word, wild = resolve_topics(question, policy)
    dinfo = resolve_dates_info(question, now)
    periods, defaulted = dinfo["periods"], dinfo["defaulted"]
    origin = origins.choose(question, arg=origin)
    area_names = [n for n in AR.from_question(question) if AR.resolve(n)]
    region = None if area_names else resolve_region(question)
    c = cfg(policy)
    q = question or ""
    if kind == "knowledge" and not any(w in q for w in c["knowledge_words"]) and             (region or area_names or not defaulted or any(w in q for w in c["plan_words"])):
        kind = "plan"                                    # 「神奈川と東京で紅葉の見ごろを教えて」は場所・時期の質問
    from . import season_place as SP
    from . import highlights as HL
    from . import combo as CB
    from . import names as NM
    from . import place_guard as PG
    if NM.is_name_question(q) and NM.lookup(q):         # 段階72 第2部 4: 名前を問う質問(「枯れた茎に氷ができる。なんというの?」)
        route = "name"
    elif kind != "event" and PG.unknown_places(q):
        route = "unknown_place"                          # 段階72 第3部: 解決できない地名を、既定の出発地や別のエリアにすり替えない
    elif NM.is_name_question(q) and kind in ("plan", "place_time") and not area_names and not region and defaulted:
        route = "knowledge"                              # 名前の辞書にない名前の質問も、知識の型(カードを探す)
    elif kind not in ("event", "difference") and not defaulted and HL.is_place_dated(q):     # 段階69 第2部 2: 場所 + 日付(「今週末、高尾山の見どころ」)
        route = "highlights_dated"
    elif kind not in ("event", "normal", "difference") and defaulted and HL.is_highlights_question(q):   # 段階65 第4部: 日付のない場所の質問(「日光の見どころ」)
        route = "highlights"
    elif kind not in ("event", "difference") and CB.is_combo_question(q):              # 段階69 第2部 4: 「AとBが見られる場所」(日付の有無とも)
        route = "combo"
    elif kind not in ("event", "difference") and not defaulted and not guide_word and SP.is_species_dated(q):   # 段階69 第2部 3: 種 + 日付(「今週末、カワセミを見たい」)。桜・ホタルは日付つきのガイド型のまま
        route = "species_dated"
    elif (kind not in ("event", "normal", "difference", "chat") or (kind == "normal" and any(w in q for w in SP.cfg().get("over_normal_words") or [])))             and SP.is_season_place(q):                   # 段階65 第2部: 「梅の名所と時期」は平年の目安ではなく、名所と例年の時期    # 段階64 第3部: 日付を聞いていない「いつ・どこ」(種の名前で引く)
        route = "season_place"
    elif kind not in ("event", "normal") and defaulted and SP.is_town_question(q):      # 段階64 第4部 4: 町の名前で聞く場所の質問(「松田で有名なところ」)
        route = "town"
    elif wild and kind != "event":                       # 野草・高山植物の語は、知識の言い方(「教えて」)でも野草の経路(段階40)
        route = "wildflower"
    elif kind in ("knowledge", "difference", "chat", "normal", "event"):
        route = kind
    elif guide_word and not subjects:
        route = "guide"
    else:
        route = "plan"
    return {"question": question, "intent": kind, "route": route, "subjects": subjects or list(_default_subjects()), "guide_word": guide_word,
            "region": region, "area_names": area_names, "origin": origin["origin"], "origin_source": origin["source"],
            "periods": [[d.isoformat() for d in ds] for ds in periods], "defaulted_date": defaulted, "refine": resolve_refine(question, policy),
            **({"weekend_over": True} if dinfo["weekend_over"] else {})}   # 返事 6: 今週末が終わって次の週末で答える(あるときだけ)


def _attach_unverified(res, cond, env):
    """段階72 第5部: 未確認の名所の節を足す。上位 2 件は調べる対象にする(公式ページで確かめられたら通常の名所として記録し、確かめ済みの印を付ける)。"""
    from . import sources as S
    from . import unverified as U
    prefs = None
    if cond.get("region"):
        for r in S.load_regions()["regions"]:
            if cond["region"] in [r["name"], *(r.get("aliases") or [])]:
                prefs = set((r.get("match") or {}).get("prefectures") or []) or None
    before = res["text"]
    res["text"] = U.attach(before, cond["question"], cond.get("subjects") or [], prefs, env)
    if res["text"] != before:
        rows = U.lines_for(cond["question"], cond.get("subjects") or [], before, prefs, env)[1:]
        names = [re.sub(r"^・|\(.*$", "", x) for x in rows][: U.cfg()["verify_top"]]
        res["research_targets"] = list(res.get("research_targets") or []) + [
            {"what": "未確認の名所の確認", "where": n, "search": f"{n} 公式"} for n in names]


def _default_subjects():
    from . import ask
    return ask.load_policy()["default_subjects"]


# ---- 最低限の答え(段 4) ----

def _days(dates):
    return "・".join(f"{date.fromisoformat(str(x)[:10]).month}/{date.fromisoformat(str(x)[:10]).day}" for x in dates)


def minimal_answer(facts_doc, plan_doc=None, policy=None):
    """確認できた範囲・確認できなかったこと・確認の方法(事実は facts の値だけ。出典はその行の事実から)。必ず空でない。"""
    from . import skeleton as SK
    pol = policy or AP.load_policy()
    m = cfg(pol)["minimal"]
    t = pol["skeleton"]
    days = _days(facts_doc.get("dates") or [])
    by = {}
    for sj, sub in (facts_doc.get("subjects") or {}).items():
        for c in sub.get("candidates") or []:
            by.setdefault(c["name"], (sj, c))
    names = [p["name"] for p in SK._flat_picks(plan_doc or {})] if plan_doc else []
    if not names:                                                   # 計画がない: 今の状態の記録がある候補から(距離の近い順)
        rows = sorted((v for v in by.values() if AP.has_state_record(v[1])), key=lambda v: v[1].get("distance_km") or 9999)
        names = [v[1]["name"] for v in rows]
    seen, shown, unknown, urls = set(), [], [], []
    today = date.fromisoformat(str(facts_doc.get("now"))[:10]) if facts_doc.get("now") else None
    for n in names:
        if n in seen or n not in by or len(shown) >= m["max_items"]:
            continue
        seen.add(n)
        sj, c = by[n]
        if AP.has_state_record(c):
            shown.append(m["item"].format(name=n, state=SK.current_line(c, t, {}, today).rstrip("。")))
            u = (c.get("current") or {}).get("url")
            if u and u not in urls:
                urls.append(u)
        else:
            unknown.append(n)
    lines = [m["lead"].format(days=days) if shown else m["lead_none"].format(days=days)]
    ol = (facts_doc.get("lines") or {}).get("origin_line")
    if ol and shown:
        lines.append(ol)
    if shown:
        lines += [""] + shown
    if unknown:
        lines += ["", m["unknown_heading"], m["unknown_line"].format(names="、".join(unknown))]
    lines += ["", m["how_heading"], m["how_line"]]
    if urls:
        lines += ["", t["sources_heading"]] + urls
    return "\n".join(lines) + "\n"


# ---- 検査(段階63a 第2部) ----

def gate_check(text, facts_doc, plan_doc, gaz, offers=None):
    """段階63a 第2部: 自動修正 → 必須の 4 つの検査(answer_gates.py・data/ask/answer_contract.json)。
    → {ok, text(自動修正した文), errors(4つの検査の不合格。gate つき), warnings, fixed}"""
    from . import answer_gates as AG
    r = AG.run(text, facts_doc, plan_doc, gaz, offers)
    return {"ok": r["ok"], "text": r["text"], "errors": AG.errors_of(r), "warnings": r["warnings"], "fixed": r["fixed"]}


def fit_length(facts_doc, plan_doc, offers, defaulted, max_drop=None):
    """骨組みが字数の上限(答えの仕様の length)を超えたら、点数の低い候補から減らして作り直す。→ (骨組み, 計画, 外した候補)"""
    from . import answer_gates as AG
    from . import skeleton as SK
    text = SK.compose(facts_doc, plan_doc, offers, defaulted_date=defaulted)
    dropped = []
    keep = ((cfg().get("min_picks_kept") or {}).get("value") or 1) * max(1, len(AP.split_segments(text, plan_doc) or [None]))
    while len(text) > AG.length_limit(plan_doc, text):
        picks = SK._flat_picks(plan_doc)
        if len(picks) <= max(1, keep) or (max_drop is not None and len(dropped) >= max_drop):
            break
        worst = min(picks, key=lambda x: (x.get("score") is None, x.get("score") or 0, -(x.get("rank") or 0)))
        dropped.append(worst["name"])
        plan_doc = drop_picks(plan_doc, {worst["name"]})
        text = SK.compose(facts_doc, plan_doc, offers, defaulted_date=defaulted)
    return text, plan_doc, dropped


def drop_picks(plan_doc, names):
    """計画から、外す候補を除く(節・期間・エリアの中も)。→ 新しい計画。"""
    plan = json.loads(json.dumps(plan_doc, ensure_ascii=False))

    def walk(p):
        if not isinstance(p, dict):
            return
        if "picks" in p:
            p["picks"] = [x for x in p.get("picks") or [] if x.get("name") not in names]
        for s in p.get("sections") or []:
            s["items"] = [x for x in s.get("items") or [] if x.get("name") not in names]
        for s in p.get("segments") or []:
            walk(s.get("plan"))
        for sub in (p.get("subjects") or {}).values():
            walk(sub)
        if p.get("region_parts"):
            for rp in p["region_parts"]:
                rp["picks"] = [x for x in rp.get("picks") or [] if x not in names]
    walk(plan)
    return plan


# ---- 本体 ----

class Result(dict):
    pass


def _log_path(env=None):
    return data_path("logs/answers.jsonl", env)


def run(question, *, now=None, env=None, workdir=None, polished=None, obs_kw=None, clock=None, policy=None, quiet=False, origin=None,
        bird_refresh=None):
    """質問の文 → Result(text・status・stage・route・errors・warnings・removed・elapsed_s・refresh_pages・workdir など)。
    quiet=True(段階75 ガイドの資料): 答えの記録・直前の答え・読むページの固定・写真つきページの覚えを残さない(答えそのものは同じ)。
    bird_refresh(2026-12-15。本人の決定): None でなければ、計画の型で野鳥の集計が古いとき、材料を作る前に取り直す
    (Flow.inat_refresh に渡す引数の辞書。http_get・sleep。上限は 1 回の質問の inat_refresh.max_requests_per_question)。"""
    from . import ask
    t0 = time.monotonic()
    pol = policy or AP.load_policy()
    now = now or ask._clock()
    from . import species_alias
    question, _renamed = species_alias.normalize(question)   # 段階82 第1部: 種の名前(ひらがな・漢字)を認識した名前(カタカナ)に
    if workdir is None:                                  # 質問ごとに別の作業フォルダ(同じ秒・同じ --now の質問で記録を混ぜない)
        import uuid
        workdir = data_path(ask.load_policy()["work_dir"], env) / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
    cond = resolve(question, now, pol, origin)
    res = Result(question=question, route=cond["route"], cond=cond, workdir=str(workdir), status=STATUS_PASS, stage=None, errors=[], warnings=[],
                 removed=[], refresh_pages=[], needs_research=False, research_targets=[])
    if quiet:
        res["quiet"] = True
    try:
        if cond["route"] == "plan":
            _plan_route(res, cond, now, env, workdir, polished, obs_kw, clock, pol, t0, bird_refresh=bird_refresh)
        else:
            _other_route(res, cond, now, env, pol)
    except Exception as ex:                              # どの段でも止めない(答えを空にしない)。コードの不具合として記録に残す
        res["warnings"].append({"code": "internal_error", "detail": f"{type(ex).__name__}: {str(ex)[:160]}"})
        if not res.get("text"):
            res["text"] = _last_resort(cond, now, pol)
            res["stage"], res["status"] = 4, STATUS_DEGRADED
    if not (res.get("text") or "").strip():
        res["text"], res["stage"], res["status"] = _last_resort(cond, now, pol), 4, STATUS_DEGRADED
    if cond["route"] in ("plan", "season_place", "guide"):   # 段階72 第5部: 記録で確かめた候補のあとに、一般に知られた名所(未確認)の節
        try:
            _attach_unverified(res, cond, env)
        except (OSError, ValueError, KeyError, TypeError) as ex:
            res["warnings"].append({"code": "unverified_failed", "detail": f"{type(ex).__name__}: {str(ex)[:80]}"})
    try:                                                 # 段階69 第4部 1: 使わない出典(予想・転載)の URL・文は、どの経路でも答えに出さない
        from . import publisher as P
        txt, gone = P.strip_unused(res["text"])
        if gone and txt.strip():
            res["text"] = txt
            res["warnings"].append({"code": "unused_source_removed", "detail": f"{len(gone)}行"})
    except (OSError, KeyError, TypeError):
        pass
    res["elapsed_s"] = round(time.monotonic() - t0, 2)
    res["stage_name"] = STAGES.get(res["stage"])
    if quiet:
        _write_work(res, workdir)
        return res
    try:
        write_log(res, now, env)
    except OSError:
        pass
    try:                                                 # 段階64 第4部 3: 計画の型でない答えは、写真つきページのために覚える
        from . import answer_page as APG
        APG.remember(res, now, env)
    except (OSError, KeyError, TypeError):
        pass
    try:                                                 # 段階72 第6部 3: 案内の文は同じ会話で 1 回だけ(直前の答えにあれば出さない)
        from . import final_check as FC
        from . import offers as OF
        if FC.load_question(now, env) != question:      # 同じ質問の答え直し(調べて記録したあと)は、利用者がまだ見ていないので消さない
            res["text"] = OF.drop_repeated(res["text"], FC.load_answer(now, env))
    except (OSError, KeyError, TypeError, ValueError):
        pass
    try:                                                 # 段階69 第1部: 最終メッセージの検査(ask final-check)で、答えの本文と添えた文を見分ける
        from . import final_check as FC
        FC.remember_answer(res["text"], question, now, env)
    except (OSError, KeyError, TypeError):
        pass
    _write_work(res, workdir)
    return res


def _write_work(res, workdir):
    try:
        Path(workdir).mkdir(parents=True, exist_ok=True)
        (Path(workdir) / "final.txt").write_text(res["text"], encoding="utf-8")
        (Path(workdir) / "answer.json").write_text(json.dumps({k: v for k, v in res.items() if k != "text"}, ensure_ascii=False, indent=1, default=str),
                                                   encoding="utf-8")
    except OSError:
        pass


def log_row(res, now):
    """答えごとの記録の 1 行(段階63a 第5部): 状態・4つの検査の結果・落ちた理由・警告・フォールバックの段・外した候補の数・かかった時間。"""
    from . import answer_gates as AG
    errs = res.get("errors") or []
    checks = [{"id": g, "result": "FAIL" if any(e.get("gate") == g for e in errs) else "PASS",
               "codes": sorted({e["code"] for e in errs if e.get("gate") == g})} for g in AG.GATES]
    return {"at": now.isoformat(), "question": (res.get("question") or "")[:80], "route": res.get("route"), "status": res.get("status"),
            "stage": res.get("stage"), "stage_name": STAGES.get(res.get("stage")), "checks": checks,
            "failed": sorted({e["code"] for e in errs}), "warnings": sorted({w["code"] for w in res.get("warnings") or []}),
            "removed_candidates": len(res.get("removed") or []), "removed_lines": len(res.get("removed_lines") or []),
            "elapsed_s": res.get("elapsed_s"), "refresh_pages": len(res.get("refresh_pages") or [])}


def write_log(res, now, env=None):
    p = _log_path(env)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8", newline="") as f:
        f.write(json.dumps(log_row(res, now), ensure_ascii=False) + NL)


def read_log(env=None):
    try:
        return [json.loads(l) for l in _log_path(env).read_text(encoding="utf-8").splitlines() if l.strip()]
    except (OSError, ValueError):
        return []


def report(rows):
    """記録の集計: よく落ちる検査・よく出る警告・フォールバックの段と状態の割合・かかった時間。→ 文字列"""
    from collections import Counter
    rows = [r for r in rows if not r.get("kind")]        # 段階69: 最終メッセージの検査の記録(kind: final_check)は答えの数に入れない
    n = len(rows)
    if not n:
        return "記録がまだありません。" + NL
    fail, warn, stage, status = Counter(), Counter(), Counter(), Counter()
    for r in rows:
        fail.update(r.get("failed") or [])
        warn.update(r.get("warnings") or [])
        stage[r.get("stage_name") or str(r.get("stage"))] += 1
        status[r.get("status")] += 1
    el = sorted(r["elapsed_s"] for r in rows if isinstance(r.get("elapsed_s"), (int, float)))
    out = [f"答えの数: {n}"]
    out.append("フォールバックの段: " + "、".join(f"{k} {v}件({v * 100 // n}%)" for k, v in stage.most_common()))
    out.append("状態: " + "、".join(f"{k} {v}件({v * 100 // n}%)" for k, v in status.most_common()))
    if el:
        out.append(f"かかった時間: 中央 {el[len(el) // 2]} 秒、最大 {el[-1]} 秒")
    out.append("よく落ちる検査: " + ("、".join(f"{k} {v}" for k, v in fail.most_common(10)) or "なし"))
    out.append("よく出る警告: " + ("、".join(f"{k} {v}" for k, v in warn.most_common(10)) or "なし"))
    return NL.join(out) + NL


def _last_resort(cond, now, pol):
    """材料も作れなかったときの最低限の答え(日付と確認の方法だけ。事実を作らない)。"""
    m = cfg(pol)["minimal"]
    days = _days([d for ds in cond["periods"] for d in ds]) if cond.get("periods") else _days([now.date().isoformat()])
    return "\n".join([m["lead_none"].format(days=days), "", m["how_heading"], m["how_line"]]) + "\n"


def _plan_route(res, cond, now, env, workdir, polished, obs_kw, clock, pol, t0, bird_refresh=None):
    from . import ask
    from . import skeleton as SK
    f = ask.Flow(workdir, now=now, env=env, clock=clock, obs_kw=obs_kw)
    f.quiet = bool(res.get("quiet"))                     # 段階75: 直前の計画・計画の履歴を残さない
    periods = [[date.fromisoformat(x) for x in ds] for ds in cond["periods"]]
    dates = periods[0]
    region = cond["region"] if cond["region"] is not None else ask.load_policy().get("default_region")
    subjects = cond["subjects"]
    f.prepare(subjects, region, [d for ds in periods for d in ds], cond["origin"])
    if bird_refresh is not None:                         # 2026-12-15(本人の決定): 資料の手順でも、野鳥の集計が古ければ取り直す(段階38。上限つき)
        f.inat_refresh(**bird_refresh)                   # 対象が無ければ何もしない。テスト中・許されないときは理由を残して取りに行かない
    scope = AP.scope_of(cond["question"], cond.get("origin_source"), cond.get("refine"), pol)     # 段階72 第4部: 範囲全体・出発地の指定なし
    scoped = scope != "normal" and not cond["area_names"] and not cond.get("region")
    facts_doc = f.facts(subjects, region, dates, cond["origin"], periods=periods if len(periods) > 1 else None,
                        wide=scoped and scope == "wide")                                       # 段階74: 「遠くても」は座標のない名所も市区町村の代表点で範囲を確かめる
    if scoped:
        facts_doc["scope"] = scope
        f._save("facts.json", facts_doc)
    if cond["area_names"]:
        plan_doc = f.area_plan(cond["area_names"])
    else:
        try:
            plan_doc = f.plan(refine=cond["refine"]) if cond["refine"] else f.plan()
        except ValueError:
            plan_doc = f.plan()
    f.save_calls()
    if cond["area_names"] and not SK._flat_picks(plan_doc):                 # 段階69 第2部 5: エリアで 0 件 → そのエリアの季節の案内(「0件」だけで終わらせない)
        if _area_zero_route(res, cond, now, env, subjects):
            return
    gaz = sorted(set(ask.place_names()))
    res.update(answer_from_facts(facts_doc, plan_doc, cond["defaulted_date"], polished=polished, gaz=gaz, policy=pol, warnings=res["warnings"],
                                 over_budget=lambda: (time.monotonic() - t0) > cfg(pol)["budget_s"]["value"], workdir=workdir,
                                 names=ask.polish_names(facts_doc)))
    try:                                                 # 段階70 第1部: 「紅葉やススキ」の秋のお出かけに、ススキ・草紅葉の名所の節(例年の時期の事実だけ)
        res["text"] = _with_grass_tail(res.get("text") or "", cond, now, env)
    except (KeyError, ValueError, TypeError, OSError):
        pass
    try:
        pages = AP.refresh_targets(facts_doc, plan_doc, now=now, env=env)
        # 段階69 第4部 4: 答えに出た候補のページだけ(字数で外した候補・質問の地域の外の候補のページを読まない)
        res["refresh_pages"] = [p for p in pages if p.get("name") and p["name"] in (res.get("text") or "")]
    except (KeyError, ValueError, TypeError):
        res["refresh_pages"] = []
    try:
        if not res.get("quiet"):
            res["refresh_pages"] = _freeze_refresh(cond["question"], res["refresh_pages"], now, env, pol)
    except (OSError, ValueError, KeyError, TypeError):
        pass


def answer_from_facts(facts_doc, plan_doc, defaulted=False, *, polished=None, gaz=(), policy=None, warnings=None, over_budget=None, workdir=None,
                      names=()):
    """材料(facts)と計画 → 答え(段 1〜4。必ず空でない)。ask answer の計画の経路と、総当たりのテストが同じこれを使う。
    → {text, stage, status, errors, warnings, removed, removed_lines, by_candidate}"""
    from . import polish as PL
    pol = policy or AP.load_policy()
    over = over_budget or (lambda: False)
    out = {"errors": [], "warnings": list(warnings or []), "removed": [], "removed_lines": []}
    offers = OF.texts(plan_doc.get("offers"))
    skeleton, plan_doc, shortened = fit_length(facts_doc, plan_doc, offers, defaulted)
    if shortened:
        out["warnings"].append({"code": "too_long", "detail": "字数の上限に収めるため候補を減らした: " + "・".join(shortened)})
    if workdir is not None:
        (Path(workdir) / "skeleton.txt").write_text(skeleton, encoding="utf-8")
        (Path(workdir) / "skeleton_facts.json").write_text(json.dumps(PL.skeleton_facts(skeleton, names), ensure_ascii=False, indent=0), encoding="utf-8")
    if polished and not over():                                           # 段 1: 整えた文章
        fr = PL.check_structured(skeleton, polished, names)               # 第4部: 骨組みの事実(構造化)との照合。事実の行は骨組みの文のまま
        g = gate_check(polished, facts_doc, plan_doc, gaz, offers)
        if fr["ok"] and g["ok"]:
            return {**out, "text": g["text"], "stage": 1, "status": STATUS_PASS, "warnings": out["warnings"] + g["warnings"]}
        out["warnings"] += [{"code": e["code"], "detail": e.get("detail", ""), "where": "polished"} for e in fr["errors"]] +                            [{**e, "where": "polished"} for e in g["errors"]]
    g = gate_check(skeleton, facts_doc, plan_doc, gaz, offers)            # 段 2: 骨組み
    if g["ok"]:
        return {**out, "text": g["text"], "stage": 2, "status": STATUS_PASS, "warnings": out["warnings"] + g["warnings"]}
    out["errors"] = g["errors"]
    out["warnings"] += g["warnings"]
    if not over():                                                        # 段 3: 部分回答(第3部: 問題を候補ごと・主張ごとに外す)
        got = partial_answer(facts_doc, plan_doc, g, offers, defaulted, gaz)
        if got:
            return {**out, **got}
    return {**out, "text": minimal_answer(facts_doc, plan_doc, pol), "stage": 4, "status": STATUS_DEGRADED}   # 段 4: 最低限の答え


def partial_answer(facts_doc, plan_doc, g, offers, defaulted, gaz, max_rounds=3):
    """問題のある候補を計画から外し(候補ごと)、候補に結びつかない文の誤りはその行だけ外す(主張ごと)。外して直らない・全部の候補が外れたら None。
    → {text, stage: 3, status, removed, removed_lines, by_candidate}。危険な案内(安全の検査)を外したら BLOCKED。"""
    from . import answer_gates as AG
    from . import skeleton as SK
    removed, removed_lines, by_cand = set(), [], {}
    blocked = any(e.get("gate") == "safety" for e in g["errors"])
    text, errors, plan = g["text"], g["errors"], plan_doc
    for _ in range(max_rounds):
        loc = AG.localize(errors, text, plan)
        if loc["general"]:
            return None                                                   # どの候補・文に当たるか分からない誤り: 外しても直らない
        if loc["by_candidate"]:
            for n, es in loc["by_candidate"].items():
                by_cand.setdefault(n, []).extend({"code": e["code"], "gate": e.get("gate")} for e in es)
            removed |= set(loc["by_candidate"])
            plan = drop_picks(plan, removed)
            if not SK._flat_picks(plan):
                return None
            r = gate_check(SK.compose(facts_doc, plan, offers, defaulted_date=defaulted), facts_doc, plan, gaz, offers)
        else:
            src = text.splitlines()
            removed_lines += [src[i] for i in sorted(loc["by_line"]) if i < len(src)]
            r = gate_check(AG.drop_lines(text, set(loc["by_line"])), facts_doc, plan, gaz, offers)
        if r["ok"]:
            return {"text": r["text"], "stage": 3, "status": STATUS_BLOCKED if blocked else STATUS_DEGRADED, "removed": sorted(removed),
                    "removed_lines": removed_lines, "by_candidate": by_cand}
        blocked = blocked or any(e.get("gate") == "safety" for e in r["errors"])
        text, errors = r["text"], r["errors"]
    return None



def _season_place_route(res, cond, now, env):
    """段階64 第3部: 時期と場所の答え(名所カタログ・ガイドのカタログ・記録から。今の日付で絞らない)。"""
    from . import answer_gates as AG
    from . import observations as O
    from . import season_place as SP
    prefs = None
    if cond.get("region"):
        reg = O.resolve(cond["region"], cond["origin"], O.load_policy())
        prefs = reg.get("prefectures") or None
    got = SP.compose(cond["question"], today=now.date(), origin=cond["origin"], region=cond.get("region"), prefectures=prefs, env=env,
                     place=SP.place_filter(cond["question"]))
    res["research_targets"] = got.get("research") or []                  # 段階69 第3部: 調べる対象(利用者向けの答えには出さない)
    text, _removed = AG.delete_bad_sentences(got["text"], offers=[])
    errs = [e for e in V.generic_check(text)["errors"] if e["code"] not in ("too_few_candidates", "ask_back_only")]
    days = [date.fromisoformat(x) for ds in cond.get("periods") or [] for x in ds if x] or [now.date()]
    from . import current_status as CS
    recent = []
    for sp in SP.resolve_all(cond["question"]):                         # その種の今年の公式の現況(14 日以内。開いた質問の手元の現況と同じ決まり)
        words = [w for w in [sp.get("name"), *(sp.get("match") or []), *(sp.get("words") or [])] if w]
        if CS.open_records(cond["question"], cond, now, env, species_words=words):
            recent.append(sp["name"])
    res["season_place"] = {"species": got["species_all"], "spots": [r["name"] for r in got["spots"]], "missing": got["missing"],
                           "off_season": SP.off_season_species(got.get("season_rows") or {}, days, recent)}   # 本人の返事 2・4 と続きの 1: 時期の外の答え
    if got.get("research") and got["spots"]:                              # 段階69 第3部: 質問の場所に記録がない(ほかの場所の名所は出した)
        res.update(text=text, stage=3, status=STATUS_DEGRADED, needs_research=True, research_kind="season_place")
    elif not got["spots"]:
        res.update(text=text, stage=4, status=STATUS_DEGRADED, needs_research=True, research_kind="season_place")
    elif got["needs_research"]:                                           # 一部の種に名所の記録がない(その種は 1 文で書いた)
        res.update(text=text, stage=3, status=STATUS_DEGRADED, needs_research=True, research_kind="season_place", errors=errs)
    elif errs:
        res.update(text=text, stage=3, status=STATUS_DEGRADED, errors=errs)
    else:
        res.update(text=text, stage=2, status=STATUS_PASS)


def _insert_tail(text, tail, urls, head, after=None):
    """行の塊を足す: after の見出しの節(次の空行まで)の直後、なければ出典の見出しの前。出典の URL の並びの最後に URL を足す
    (出典のあとの案内の行の前。出典の見出しがなければ、末尾に見出しごと)。"""
    lines = text.rstrip(NL).split(NL)
    i = next((k for k, l in enumerate(lines) if l.strip() == head), len(lines))
    body, src = lines[:i], lines[i + 1:] if i < len(lines) else []
    j = next((k for k, l in enumerate(body) if after and l.strip() == after), None)
    if j is not None:
        e = next((k for k in range(j + 1, len(body)) if not body[k].strip()), len(body))
        rest = body[e:]
        while rest and not rest[0].strip():
            rest.pop(0)
        body = body[:e] + [""] + tail + ([""] + rest if rest else [])
    else:
        while body and not body[-1].strip():
            body.pop()
        body = body + [""] + tail
    while body and not body[-1].strip():
        body.pop()
    n = next((k for k, l in enumerate(src) if not l.strip()), len(src))      # 出典の並び(最初の空行まで)
    new = [u for u in urls if u not in src[:n] and not any(u in l for l in src[:n])]
    src = src[:n] + new + src[n:]
    if not src:
        return NL.join(body) + NL
    return NL.join(body + ["", head] + src) + NL


def _with_grass_tail(text, cond, now, env):
    """段階70 第1部: 計画の型の答えに、ススキ・草紅葉の名所の節を足す(「今年の情報が確認できていない候補」の節のあと。なければ出典の前)。
    質問にススキ・草紅葉の語か秋のお出かけの語があり、対象の日が秋の月のときだけ(season_place.grass_tail)。"""
    from . import observations as O
    from . import season_place as SP
    if not text.strip():
        return text
    prefs = None
    if cond.get("region"):
        prefs = O.resolve(cond["region"], cond["origin"], O.load_policy()).get("prefectures") or None
    on = [date.fromisoformat(d) for ds in cond["periods"] for d in ds]
    tail, urls = SP.grass_tail(cond["question"], today=now.date(), on=on, origin=cond["origin"], prefectures=prefs, env=env)
    if not tail:
        return text
    sk = AP.load_policy()["skeleton"]
    return _insert_tail(text, tail, urls, sk["sources_heading"], after=sk["no_this_year_heading"])


def _with_knowledge_tail(text, cond, now, env):
    """知識の答えの、出典の見出しの前に「いつ・どこで」の短い一覧(名所カタログ・ガイドのカタログ・記録から。最大 5 件)を足す。出典も足す。"""
    from . import observations as O
    from . import season_place as SP
    prefs = None
    if cond.get("region"):
        prefs = O.resolve(cond["region"], cond["origin"], O.load_policy()).get("prefectures") or None
    try:
        tail, urls = SP.knowledge_tail(cond["question"], today=now.date(), origin=cond["origin"], prefectures=prefs, env=env)
    except (KeyError, ValueError, TypeError, OSError):
        return text
    if not tail:
        return text
    head = SP.cfg()["text"]["sources_heading"]
    lines = text.rstrip(NL).split(NL)
    i = next((k for k, l in enumerate(lines) if l.strip() == head), len(lines))
    body, src = lines[:i], lines[i + 1:] if i < len(lines) else []
    while body and not body[-1].strip():
        body.pop()
    src = src + [u for u in urls if u not in src]
    from . import intent
    note = intent.cfg().get("secondary_note")
    j = next((k for k, l in enumerate(body) if note and l.strip() == note), None)   # 確かさの補足(紹介サイトの記載)は最後に
    if j is not None:
        rest = [l for l in body[j:] if l.strip()]
        body = body[:j]
        while body and not body[-1].strip():
            body.pop()
        out = body + [""] + tail + [""] + rest + ["", head] + src
    else:
        out = body + [""] + tail + ["", head] + src
    return NL.join(out) + NL


def _other_route(res, cond, now, env, pol):
    """知識・違い・雑談・平年・行事・野草・ガイド型(facts を持たない経路)。"""
    from . import intent
    q = cond["question"]
    today = now.date()
    text = None
    if cond["route"] == "season_place":
        _season_place_route(res, cond, now, env)
        return
    if cond["route"] == "unknown_place":                 # 段階72 第3部: 解決できない地名は調べる対象にする(箱根や横浜の答えにしない)
        from . import place_guard as PG
        text, targets, found = PG.compose(q, PG.unknown_places(q, env), cond["subjects"], env=env)
        if found:                                        # 調べて記録した事実がある: その事実で答える
            res.update(text=text, stage=2, status=STATUS_PASS)
        else:
            res.update(text=text, stage=4, status=STATUS_DEGRADED, needs_research=True, research_kind="place", research_targets=targets)
        return
    if cond["route"] == "name":                          # 段階72 第2部 4
        from . import names as NM
        text = NM.compose(q, env=env)
        if text:
            res.update(text=text, stage=2, status=STATUS_PASS)
            return
        cond = dict(cond, route="knowledge")
    if cond["route"] in ("highlights_dated", "species_dated", "combo"):
        _dated_route(res, cond, now, env)
        return
    if cond["route"] == "highlights":
        from . import answer_gates as AG
        from . import highlights as HL
        got = HL.compose(q, today=today, env=env)
        text, _removed = AG.delete_bad_sentences(got["text"], offers=[])
        res["highlights"] = {"places": got["places"], "cards": got["cards"], "spots": got["spots"]}
        if got["needs_research"]:
            res.update(text=text, stage=4, status=STATUS_DEGRADED, needs_research=True, research_kind="knowledge",
                       research_targets=[{"what": "見どころ", "where": p, "search": f"{p} 自然 見どころ 公式"} for p in got["places"]])
        else:
            res.update(text=text, stage=2, status=STATUS_PASS)
        return
    if cond["route"] == "town":
        from . import answer_gates as AG
        from . import season_place as SP
        got = SP.compose_town(q, origin=cond["origin"], env=env)
        text, _removed = AG.delete_bad_sentences(got["text"], offers=[])
        res["town"] = {"town": got["town"], "spots": [r["name"] for r in got["spots"]]}
        if got["needs_research"]:
            res.update(text=text, stage=4, status=STATUS_DEGRADED, needs_research=True, research_kind="season_place",
                       research_targets=[{"what": "名所", "where": got["town"], "search": f"{got['town']} 名所 自然 公式"}])
        else:
            res.update(text=text, stage=2, status=STATUS_PASS)
        return
    if cond["route"] in ("knowledge", "difference", "chat", "normal", "event"):
        text = intent.compose(q, today=today)
        if text is not None:
            errs = intent.check_event(text, today) if cond["route"] == "event" else intent.check(text, intent.cards_for(q))
            if not errs:
                if cond["route"] in ("knowledge", "chat"):
                    text = _with_knowledge_tail(text, cond, now, env)       # 段階64 第4部: いつ・どこ は最後に短く
                res.update(text=text, stage=2, status=STATUS_PASS)
                return
            res["errors"] = [{"code": e["code"], "detail": e.get("detail", "")} for e in errs]
            text = None
        if cond["route"] == "event":
            res.update(text=intent.event_none_line(q) + "\n", stage=4, status=STATUS_DEGRADED)
            return
        res["needs_research"] = True                                     # 先に調べてカードに記録すると、次は資料から答えられる
        if cond["guide_word"] or resolve_topics(q, pol)[0]:
            cond = {**cond, "route": "guide", "guide_word": cond["guide_word"] or _first_guide_word(q)}
    if cond["route"] == "wildflower":
        from . import wildflower as WF
        d = [date.fromisoformat(x) for ds in cond["periods"] for x in ds][0]
        text = WF.overview(month=None, date_=d.isoformat())["text"]
    elif cond["route"] == "guide" and cond.get("guide_word"):
        text = _guide_text(cond["guide_word"], [date.fromisoformat(x) for ds in cond["periods"] for x in ds][0], cond["origin"])
    if text:
        from . import answer_gates as AG
        text = AG.strip_old_list(text)                                    # 段階64 第2部 4: 古い一覧の形を答えに出さない
        r = V.generic_check(text)
        errs = [e for e in r["errors"] if e["code"] not in ("too_few_candidates", "ask_back_only")]
        if not errs:
            res.update(text=text, stage=2, status=STATUS_PASS if not res["needs_research"] else STATUS_DEGRADED)
            return
        stripped = V.generic_strip(text, {"errors": errs})
        if stripped.strip() and not [e for e in V.generic_check(stripped)["errors"] if e["code"] not in ("too_few_candidates", "ask_back_only")]:
            res.update(text=stripped, stage=3, status=STATUS_DEGRADED, errors=errs)
            return
    m = cfg(pol)
    topic = (cond.get("guide_word") or _first_guide_word(q) or q.strip().rstrip("?？。"))[:20]
    res["research_targets"] = [{"what": topic, "where": None, "search": f"{topic} 解説 公式"}]
    res.update(text="\n".join([m["knowledge_none"].format(topic=topic), "", m["minimal"]["how_heading"], m["knowledge_how"]]) + "\n",
               stage=4, status=STATUS_DEGRADED, needs_research=True)


def _freeze_refresh(question, pages, now, env, pol):
    """段階69 第4部 4: 同じ質問の 1 回目の答えで読むページを決める。答え直し(有効時間の内)では、1 回目に決めたページの中だけ(新しく足さない)。"""
    c = cfg(pol)
    p = data_path(c["refresh_rounds_file"], env)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    key = re.sub(r"\s+", "", question or "")
    prev = doc.get(key)
    if prev:
        at = datetime.fromisoformat(prev["at"])
        if timedelta(0) <= now - at <= timedelta(hours=c["refresh_rerun_hours"]["value"]):
            return [x for x in pages if x["url"] in set(prev["urls"])]
    doc = {k: v for k, v in doc.items() if k != key and now - datetime.fromisoformat(v["at"]) <= timedelta(hours=c["refresh_rerun_hours"]["value"])}
    doc[key] = {"at": now.isoformat(), "urls": [x["url"] for x in pages]}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return pages


def _area_zero_route(res, cond, now, env, subjects):
    from . import answer_gates as AG
    from . import areas as AR
    from . import highlights as HL
    names = [n for n in cond["area_names"] if AR.resolve(n)]
    if not names:
        return False
    got = HL.compose("・".join(names), today=now.date(), env=env, on=_on_dates(cond))
    if not got or got["needs_research"]:
        return False
    L = AR.load()["lines"]
    label = "・".join(L["subject_labels"].get(s, s) for s in subjects)
    text = L["zero_lead"].format(name="・".join(names), label=label) + NL + got["text"]
    text, _removed = AG.delete_bad_sentences(text, offers=[])
    res.update(text=text, stage=2, status=STATUS_DEGRADED, route="area_season", highlights={"places": got["places"], "cards": got["cards"]})
    return True


def _on_dates(cond):
    return [date.fromisoformat(x) for ds in cond["periods"] for x in ds]


def _dated_route(res, cond, now, env):
    """段階69 第2部: 場所 + 日付(見どころ + その日の見込み)・種 + 日付(その種の名所 + その日の見込み・記録)・組み合わせ。"""
    from . import answer_gates as AG
    q = cond["question"]
    on = _on_dates(cond)
    if cond["route"] == "highlights_dated":
        from . import highlights as HL
        got = HL.compose(q, today=now.date(), env=env, on=on)
        res["highlights"] = {"places": got["places"], "cards": got["cards"], "spots": got["spots"]}
        nr = got["needs_research"]
    elif cond["route"] == "species_dated":
        from . import observations as O
        from . import season_place as SP
        prefs = None
        if cond.get("region"):
            prefs = O.resolve(cond["region"], cond["origin"], O.load_policy()).get("prefectures") or None
        got = SP.compose_dated(q, today=now.date(), on=on, origin=cond["origin"], region=cond.get("region"), prefectures=prefs, env=env)
        res["season_place"] = {"species": got["species_all"], "spots": [r["name"] for r in got["spots"]], "missing": got["missing"],
                               "subjects": {r["name"]: r.get("subject") for r in got["spots"]}}        # 名所の材料の対象(資料の候補の対象に使う)
        nr = got["needs_research"]
    else:
        from . import combo as CB
        got = CB.compose(q, origin=cond["origin"], on=None if cond["defaulted_date"] else on, today=now.date(), env=env)
        res["combo"] = {"same": got["same"], "near": got["near"]}
        nr = False
    text, _removed = AG.delete_bad_sentences(got["text"], offers=[])
    errs = [e for e in V.generic_check(text)["errors"] if e["code"] not in ("too_few_candidates", "ask_back_only")]
    if nr:
        res.update(text=text, stage=3 if errs else 2, status=STATUS_DEGRADED, needs_research=True,
                   research_kind="season_place" if cond["route"] == "species_dated" else "knowledge", errors=errs,
                   research_targets=[{"what": w, "where": None, "search": f"{w} 名所 時期 公式"} for w in (got.get("missing") or [])]
                   or [{"what": "見どころ", "where": p, "search": f"{p} 自然 見どころ 公式"} for p in (got.get("places") or [])])
    else:
        res.update(text=text, stage=3 if errs else 2, status=STATUS_DEGRADED if errs else STATUS_PASS, errors=errs)


def _first_guide_word(q):
    words, _ = _theme_words()
    return next((w for w in sorted(words, key=len, reverse=True) if w in (q or "")), None)


def _guide_text(word, on, origin):
    from . import guide
    pol = guide.load_policy()
    got = guide.theme_of(word, pol)
    if not got:
        return None
    entries = guide.build()[0]
    found = guide.find(entries, themes=set(got["themes"]), kinds=got.get("kinds") or [], on=on, policy=pol, origin=origin)
    _o, line = guide.origin_line_for(origin)
    text = guide.render_brief(found, pol, origin_line=line, on=on, themes=set(got["themes"]))
    return None if guide.forbidden_in_answer(text, pol) else text


# ---- CLI(ask.py から呼ぶ) ----

def print_result(res, out, err, as_json=False):
    if as_json:
        out.write(json.dumps({k: v for k, v in res.items()}, ensure_ascii=False, indent=1, default=str) + "\n")
        return
    out.write(res["text"])
    err.write(f"状態: {res['status']}(段 {res['stage']}: {res.get('stage_name')})・{res['elapsed_s']}秒・作業フォルダ {res['workdir']}\n")
    for p in res.get("refresh_pages") or []:
        err.write(f"読むページ: {p['url']}({p['name']}。最後に読んだのは {p.get('last_read') or 'まだ'})\n")
    if res.get("research_targets"):                     # 段階69 第3部: 調べる対象(構造化)。利用者に聞かずに調べて記録し、ask answer をやり直す
        err.write("調べる: " + json.dumps(res["research_targets"], ensure_ascii=False) + "\n")
    if res.get("needs_research") and res.get("research_kind") == "season_place":
        err.write("名所の記録が足りません: 公式ページ(なければ紹介サイト)の本文を読み、ask record で kind(種)と typical(例年の時期)を記録してから、"
                  "もう一度 ask answer を実行します(最大3ページ。検索の要約は記録しない)\n")
    elif res.get("needs_research") and res.get("research_kind") != "place":      # 段階72 第3部: 地名の調べは「調べる:」だけ
        err.write("資料が足りません: 公的な解説を読んで ask knowledge add で記録すると、次は資料から答えられます\n")
