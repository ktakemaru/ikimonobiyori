"""段階75 第1部: ガイドの資料(`ask brief`)。通信しない。

今の計画(ask answer と同じ材料・同じ候補の選び方)から、AI がガイドとして答えを書くための資料を 1 つにまとめる:
質問と日付・候補と順位・確かめた事実(F001…。照らす値を項目に分けて持つ)・知識カード(K001…)・足りないもの・決まり。
骨組み(skeleton)と整え(polish)は通さない。資料はデータ置き場の briefs/<id>.json と、人が読む briefs/<id>.md。
同じ質問・同じ now・同じ記録なら同じ資料(決定的。作業の時刻・作業フォルダの名前は資料に入れない)。
承認待ちの情報源の事実と、使わない情報源(予想・転載)の事実は入れない。
値と語は data/ask/guide_mode.yaml。照らす値の取り出し(values)は ask verify --brief(guide_verify.py)と同じ関数。"""
import hashlib
import json
import re
import shutil
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

from . import origins as OR
from . import yamlcache
from .paths import DATA_FILES_DIR, data_path

CONFIG = DATA_FILES_DIR / "ask" / "guide_mode.yaml"
NL = "\n"
URL_RE = re.compile(r"https?://[^\s)）」>]+")


def cfg():
    return yamlcache.load(CONFIG)


def answer_form(c=None):
    """答えの形の切り替え(classic / guide)。既定は今までの形。"""
    c = c or cfg()
    f = c.get("answer_form") or "classic"
    return f if f in (c.get("answer_forms") or ["classic"]) else "classic"


# ---- 照らす値の取り出し(資料と裏取りで同じ関数) ----

_Z2H = str.maketrans("０１２３４５６７８９：／－～", "0123456789:/-〜")


def _h(s):
    return (s or "").translate(_Z2H).replace("～", "〜")


def norm_state(w, c=None):
    c = c or cfg()
    for a, b in (c.get("state_norm") or {}).items():
        w = w.replace(a, b)
    return w


_ERA = {"令和": 2018, "平成": 1988, "昭和": 1925}


def seireki(text):
    """和暦の年(令和8年・平成27年度・令和元年)を西暦(2026年)にする(段階77 第1部 4)。"""
    def rep(m):
        n = 1 if m.group(2) == "元" else int(m.group(2))
        return f"{_ERA[m.group(1)] + n}年" + (m.group(3) or "")
    return re.sub(r"(令和|平成|昭和)(元|\d{1,2})年(度)?", rep, text or "")


def values(text, c=None):
    """文 → 照らす値 {dates: [M/D], years, months: [M], jun: [M月上旬…], times: [H:MM], money: [数], phones: [数字], urls, states}。
    和暦は西暦として読む(段階77)。"""
    c = c or cfg()
    raw = seireki(text or "")
    urls = sorted(set(URL_RE.findall(raw)))
    t = _h(URL_RE.sub(" ", raw))
    dates, years, months, jun, times, money, phones = set(), set(), set(), set(), set(), set(), set()
    for m in re.finditer(r"(?<!\d)(\d{3,4})-(\d{2,4})-(\d{4})(?!\d)|(?<!\d)0\d{1,4}-\d{1,4}-\d{3,4}(?!\d)", t):
        phones.add(re.sub(r"\D", "", m.group(0)))
    t2 = re.sub(r"(?<!\d)0\d{1,4}-\d{1,4}-\d{3,4}(?!\d)", " ", t)
    for m in re.finditer(r"(\d{4})-(\d{1,2})-(\d{1,2})", t2):
        years.add(m.group(1))
        dates.add(f"{int(m.group(2))}/{int(m.group(3))}")
        months.add(str(int(m.group(2))))
    t3 = re.sub(r"\d{4}-\d{1,2}-\d{1,2}(T[\d:+]+)?", " ", t2)
    for m in re.finditer(r"(\d{4})年", t3):
        years.add(m.group(1))
    for m in re.finditer(r"(?<![\d.])(\d{1,2})月(\d{1,2})日", t3):
        dates.add(f"{int(m.group(1))}/{int(m.group(2))}")
        months.add(str(int(m.group(1))))
    for m in re.finditer(r"(?<![\d./])(\d{1,2})/(\d{1,2})(?![\d/])", t3):
        mo, d = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            dates.add(f"{mo}/{d}")
            months.add(str(mo))
    for m in re.finditer(r"(?<![\d.])(\d{1,2})月(?!\d)", t3):
        months.add(str(int(m.group(1))))
    for m in re.finditer(r"(?<![\d./])(\d{1,2})\s*[〜~～\-ー]\s*(\d{1,2})月", t3):      # 段階77: 「11〜2月」の前の月も月として読む
        if 1 <= int(m.group(1)) <= 12:
            months.add(str(int(m.group(1))))
    for m in re.finditer(r"(?<![\d.])(\d{1,2})月(上旬|中旬|下旬)", t3):
        jun.add(f"{int(m.group(1))}月{m.group(2)}")
    for m in re.finditer(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", t3):
        times.add(f"{int(m.group(1))}:{m.group(2)}")
    for m in re.finditer(r"(?<![\d月/])(\d{1,2})時(?:(\d{1,2})分)?", t3):
        times.add(f"{int(m.group(1))}:{int(m.group(2) or 0):02d}")
    for m in re.finditer(r"([\d,]+)\s*円", t3):
        money.add(m.group(1).replace(",", ""))
    if "無料" in t3:
        money.add("無料")
    people = {m.group(1) for m in re.finditer(r"(?<![\d:])(\d+)\s*(?:人|名)(?!所|物)", t3)}
    phrases = set()
    for pat, word in c.get("state_phrases") or []:            # 2026-12-26: 「見頃前」「見頃はまだこれから」「見頃を過ぎた」を先に読み、その中の「見頃」を拾わない
        t3, n = re.subn(pat, " ", t3)
        if n:
            phrases.add(word)
    states = sorted(phrases | {norm_state(w, c) for w in c["state_words"] if w in t3})
    return {"dates": sorted(dates), "years": sorted(years), "months": sorted(months), "jun": sorted(jun), "times": sorted(times),
            "money": sorted(money), "phones": sorted(phones), "urls": urls, "states": states, "people": sorted(people)}


def has_any(words, s):
    return any(w in (s or "") for w in words)


# ---- 資料の材料 ----

def _md(iso):
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (TypeError, ValueError):
        return None
    return f"{d.month}/{d.day}"


def _pending_urls():
    """台帳で承認されていない情報源の URL(資料に入れない)。"""
    from . import sources as S
    out = set()
    for p in sorted((DATA_FILES_DIR / "sources").glob("*.yaml")):
        if p.name == "policy.yaml":
            continue
        try:
            doc = yamlcache.load(p) or {}
        except (OSError, ValueError):
            continue
        for s in doc.get("sources") or []:
            if s.get("url") and not S.is_approved(s):
                out.add(s["url"])
    return out


def _town_candidates(F, cands, towns, cond, c, label=None, areas=()):
    """段階80 の追記: 質問の市区町村の名所を候補と事実に足し、ほかの市区町村の候補(既定の出発地の近くの名所など)と、その事実を外す。
    label: 広い地域の名前で聞かれたとき(「伊豆」)の地域の名前(候補の理由に出す。段階80 の追記2)。"""
    from . import guide_materials as GM
    T = c["town_candidates"]
    have = {r["name"] for r in cands}
    for town in towns:
        for s in _subject_spots(GM.town_spots(town, cond.get("origin")), cond, c):
            _add_town_spot(F, s, have, cands, label or town, c)
    keep =[r for r in cands if GM.in_town(r["name"], r.get("city"), towns) or (areas and _in_areas(r, areas))]
    kept = {r["name"] for r in keep}
    dropped = {r["name"] for r in cands} - kept
    words = list(kept) + towns + [re.sub(r"(市|町|村|区)$", "", t) for t in towns] + ([label] if label else [])

    def stays(f):
        pl = f.get("place")
        if pl:
            return not (pl in dropped or re.sub(r"\(.*$", "", pl) in dropped)
        return any(w and w in (f.get("content") or "") for w in words)      # 場所の欄のない行(コードの答えの行)は、その市区町村の話だけ
    F.rows[:] = [f for f in F.rows if stays(f)]
    for i, f in enumerate(F.rows):                        # 番号を振り直す(このあと足す事実と重ならないように)
        f["id"] = f"F{i + 1:03d}"
    return keep, dropped


def _add_town_spot(F, s, have, cands, where, c):
    """市区町村の名所の 1 件(guide_materials.town_spots の行)→ 例年の時期の事実と候補の行(basis: town)を足す。→ 足した候補の行か None。
    _town_candidates と、山の名前から入れる候補 _mountain_named_town で同じ形。"""
    T = c["town_candidates"]
    loc = f"{s.get('prefecture') or ''}{s.get('city') or ''}"
    for text, kind in s["seasons"]:
        if any(f.get("place") == s["name"] and f.get("url") == s.get("url") and f["kind"] == "typical" for f in F.rows):
            continue                              # 同じ名所・同じ出典の例年の時期がもうある(読んだ事実の記録の行)
        F.add("typical", f"{s['name']}({loc}): " + ("" if text.startswith("例年") else "例年 ") + f"{text}" + (f"({kind})" if kind else "") + (T["tentative_note"] if s["tentative"] else ""),
              place=s["name"], source=s.get("publisher"), url=s.get("url"), source_class=s.get("source_class"),
              extra={"_pref": s.get("prefecture"), "_city": s.get("city")})
    if s["name"] in have:
        return None
    have.add(s["name"])
    row = {"subject": None, "rank": None, "name": s["name"], "chosen": False, "basis": "town",
           "group": _group_of(s.get("prefecture"), c), "prefecture": s.get("prefecture"), "city": s.get("city"),
           "theme": "・".join(s["kinds"][:3]) or None,
           "reasons": [T["label"].format(town=where)] + ([T["tentative_label"]] if s["tentative"] else [])}
    cands.append(row)
    return row


# 山の名前を挙げた質問(2026-11-28 利用者の決定。docs/mountain-named-report.md): 質問の中の山(sites.yaml の名前。括弧の前の部分)と、
# 名所の結びつき(カタログの site_ref・観察の名所の mountain_site_ref・catalog_ref 先のカタログの site_ref)が同じ ID の名所を候補に入れる。
# 今ある候補は外さず、順番も変えない(末尾に足す)。順位・見込み・例年の時期は、今ある計画の行・市区町村の名所の行のまま(作らない)。

def _asked_mountains(question, ix):
    """質問の文 → 質問に挙げた山の site_ref の一覧。sites.yaml の名前(全体か、括弧の前の部分)と、質問から取り出した場所の語が同じものだけ。
    出発地として挙げた名前(「○○から」「○○発」)は除く(_question_areas と同じ)。"""
    from . import research as RS
    by = {}
    for name, ref in ix["mountains"].items():
        for n in {name, re.split(r"[(（]", name)[0].strip()}:
            if n:
                by.setdefault(n, ref)
    out = []
    for w in RS.question_places(question):
        ref = by.get(w)
        if ref and ref not in out and not OR.mentions_as_origin(question, w):
            out.append(ref)
    return out


def _mountain_groups(ref, ix):
    """山の site_ref → その山に結びついた名所の組の一覧 [[id, ...]]。カタログの件は、その件を catalog_ref で借りる観察の名所と 1 組にする
    (同じ名所を二重に入れない)。観察の名所の mountain_site_ref は、その名所だけの組。"""
    groups = []
    for cid, e in ix["catalog"].items():
        if e.get("site_ref") == ref:
            groups.append([sid for sid, s in ix["spots"].items() if s.get("catalog_ref") == cid] + [cid])
    for sid, s in ix["spots"].items():
        if s.get("mountain_site_ref") == ref and not any(sid in g for g in groups):
            groups.append([sid])
    return groups


def _entry_subjects(eid, ix):
    e = ix["catalog"].get(eid)
    if e:
        return list(e.get("subjects") or [])
    s = ix["spots"].get(eid) or {}
    return [s["subject"]] if s.get("subject") else []


def _mountain_targets(question, cond, cands, c):
    """→ [(山の site_ref, 名所の組 [id, ...])]。設定で切っているとき・対象を絞らない質問(対象が既定のまま)・質問の対象と合わない名所・
    もう候補にある名所(id か名前が同じ)は入れない。"""
    from . import ask
    M = c.get("mountain_named_candidates") or {}
    if not M.get("enabled"):
        return []
    subs = set(cond.get("subjects") or [])
    if not subs or subs == set(ask.load_policy()["default_subjects"]):
        return []                                         # 対象を絞らない質問(「○○の見どころ」)は、今の高尾山の動きに合わせて入れない
    ix = _place_index()
    T = c["town_candidates"]
    have_ids = {r.get(PLACE_SRC_KEY) for r in cands if r.get(PLACE_SRC_KEY)}
    have_names = {r["name"] for r in cands}
    out = []
    for ref in _asked_mountains(question, ix):
        for g in _mountain_groups(ref, ix):
            if not any(T["subject_of"].get(sj) in subs for eid in g for sj in _entry_subjects(eid, ix)):
                continue
            names = {(ix["catalog"].get(eid) or ix["spots"].get(eid) or {}).get("name") for eid in g}
            if have_ids & set(g) or have_names & names:
                continue
            out.append((ref, g))
    return out


def _brought_facts(r, facts, kinds=None):
    """候補の 1 件 → その候補の事実(場所が候補の名前か、まとめた名前のもの)の一覧。kinds を渡すと、その種類だけ。"""
    names = {r.get("name"), *(r.get("merged_from") or [])} - {None}
    return [f for f in facts if f.get("place") in names and (kinds is None or f.get("kind") in kinds)]


def _cands_for_needs(cands, facts, c):
    """「資料が薄いか」(research.needs)に数える候補。山の名前から足した候補のうち、今年の現況・例年の時期の事実(設定 thin_fact_kinds)を
    1 つも連れてこなかったものは数えない(足す前と同じ「調べる」を残す。指示書 docs/mountain-named-2-instructions.md 第 2 部)。"""
    M = c.get("mountain_named_candidates") or {}
    kinds = set(M.get("thin_fact_kinds") or [])
    if not M.get("mark_key") or not kinds:
        return cands
    return [r for r in cands if r.get(M["mark_key"]) != M["mark_value"] or _brought_facts(r, facts, kinds)]


def asked_mountain(question, cands, facts, c):
    """資料のいちばん上の asked_mountain(指示書 docs/mountain-named-2-instructions.md 第 3 部)。山の名前から候補を足した資料だけ(ほかは None)。
    → {site_ref, name(sites.yaml の名前), candidates: [{name, outlook, facts: [事実の id]}]}。新しい値を作らず、候補と事実に今ある値を写すだけ。
    入れるのは、質問に挙げた山(_asked_mountains)のうち、足した候補(mark_key の印)がその山の名所の組(_mountain_groups)に当たる最初の山。
    その山の名所でもとから候補にあるものは、足した候補があるときだけ一緒に並べる(足した候補が無い資料は None)。"""
    M = c.get("mountain_named_candidates") or {}
    if not M.get("enabled") or not any(r.get(M["mark_key"]) == M["mark_value"] for r in cands):
        return None
    ix = _place_index()
    name_of = {}
    for n, ref in ix["mountains"].items():
        name_of.setdefault(ref, n)
    for ref in _asked_mountains(question, ix):
        ids = {eid for g in _mountain_groups(ref, ix) for eid in g}
        rows = [r for r in cands if (r.get("place_id") or "").split(":", 1)[-1] in ids]
        if not any(r.get(M["mark_key"]) == M["mark_value"] for r in rows):
            continue
        return {"site_ref": ref, "name": name_of.get(ref),
                "candidates": [{"name": r["name"], "outlook": r.get("outlook"), "facts": [f["id"] for f in _brought_facts(r, facts)]} for r in rows]}
    return None


# ---- 名所の名前を挙げた質問(2026-12-16 の指示書 5-4。仮置き) ----

def _spot_key(name):
    from . import observations as O
    return O._key(re.sub(r"[(（].*$", "", name or ""))


def named_places(question, c=None, env=None):
    """質問の文 → 名指しされた場所の一覧 [{name: 名所の表の名前(括弧の前), word: 質問に出た語}](出てくる順)。
    名所の表(guide_materials の索引。都県の分かるもの)の名前・別名辞書の別名・省いた言い方(named_place.drop_words)に当てる。
    山(山の仕組みが受け持つ)・エリア・地域・市区町村と同じ名前と、出発地として挙げた名前は入れない。長い名前を先に当てる。"""
    from . import areas as AREAS
    from . import guide_materials as GM
    from . import observations as O
    from . import research as RS
    from . import sources as S
    c = c or cfg()
    N = c.get("named_place") or {}
    q = question or ""
    if not N.get("enabled") or not q:
        return []
    mountains = {x for n in _place_index()["mountains"] for x in (n, re.split(r"[(（]", n)[0].strip())}
    regions = {x for r in S.load_regions()["regions"] for x in [r["name"], *(r.get("aliases") or [])]}
    munis = RS._municipalities()
    table = {}
    for n, info in GM._index().items():
        base = re.split(r"[(（]", n)[0].strip()
        if not info.get("prefecture") or not base:
            continue
        table.setdefault(base, base)
        short = base
        for w in N.get("drop_words") or []:
            short = short.replace(w, "")
        table.setdefault(short, base)
    heads = {}                                            # 2026-12-17(仮置き): 「葛西臨海公園」= 葛西臨海公園 鳥類園。空白の前が施設の名前で終わり、1 つに決まるものだけ
    for base in set(table.values()):
        head = base.split()[0]
        if head != base and head.endswith(tuple(N.get("head_suffixes") or [])):
            heads.setdefault(head, []).append(base)
    for head, bases in heads.items():
        if len(bases) == 1:
            table.setdefault(head, bases[0])
    for a, o in O.place_alias_table(env).items():
        base = re.split(r"[(（]", o)[0].strip()
        if base in table:
            table[re.split(r"[(（]", a)[0].strip()] = table[base]
    hits, taken = [], []
    before = re.compile("(?:" + "|".join(map(re.escape, N["before_words"])) + ")$")
    after = re.compile("(?:" + "|".join(map(re.escape, N["after_words"])) + ")")
    part = re.compile(r"[一-龥々ァ-ヶー]")
    for w in sorted(table, key=len, reverse=True):
        if len(w) < N["min_chars"] or w not in q or w in mountains or w in regions or AREAS.resolve(w) \
                or any(w + s in munis for s in ("", "市", "町", "村", "区")) or OR.mentions_as_origin(q, w):
            continue
        for m in re.finditer(re.escape(w), q):
            a, b = m.span()
            if any(x < b and a < y for x, y in taken):
                continue
            if a and part.match(q[a - 1]) and not before.search(q[:a]):
                continue
            if b < len(q) and part.match(q[b]) and not after.match(q[b:]):
                continue
            taken.append((a, b))
            hits.append((a, {"name": table[w], "word": w}))
    out = []
    for _a, h in sorted(hits, key=lambda x: x[0]):
        if h["name"] not in [x["name"] for x in out]:
            out.append(h)
    return out


def _named_rows(name, cands):
    """名指しの場所 → 候補のうち同じ場所の行(括弧の前の名前か、まとめた名前が同じもの)。"""
    return [r for r in cands if any(_spot_key(n) == _spot_key(name) for n in [r.get("name"), *(r.get("merged_from") or [])])]


def _named_place_cands(question, cond, cands, picks, workdir, c, env=None):
    """名指しの場所が候補に無ければ末尾に足す(計画の順位にあれば計画の行の形、無ければ聞かれた場所の行)。→ 名指しの場所の一覧。"""
    N = c.get("named_place") or {}
    if not N.get("enabled") or cond.get("route") not in (N.get("routes") or []) or cond.get("area_names") or cond.get("region"):
        return []
    from . import guide_materials as GM
    named = named_places(question, c, env)
    p = Path(workdir) / "answer_plan.json"
    parts = _plan_parts(json.loads(p.read_text(encoding="utf-8"))) if named and p.exists() else []
    for x in named:
        if _named_rows(x["name"], cands):
            continue
        hit = next(((r, sj) for sj, rk, _pk, _ny in parts for r in rk
                    if isinstance(r, dict) and r.get("name") and _spot_key(r["name"]) == _spot_key(x["name"])), None)
        if hit is not None:
            row = _plan_row(hit[0], picks, hit[1])
        else:
            info = next((GM.place_info(n) for n in GM._index() if _spot_key(n) == _spot_key(x["name"]) and GM.place_info(n).get("prefecture")), {})
            subs = cond.get("subjects") or []
            row = {"subject": subs[0] if len(subs) == 1 else None, "rank": None, "name": x["name"], "chosen": False, "basis": "town",
                   "prefecture": info.get("prefecture"), "city": info.get("city"), "reasons": [N["tag"]]}
        row[N["mark_key"]] = N["mark_value"]
        cands.append(row)
    return named


def asked_place(named, cands, facts, sobs, c):
    """資料の asked_place(asked_mountain と同じ形)。→ {name, word, candidates: [{name, outlook, facts}], this_year: 今年の情報があるか,
    obs: [地域の観察記録の id]} の一覧。名指しの場所が無ければ None。新しい値は作らず、候補と事実に今ある値を写すだけ。"""
    have = places_with_current(facts)
    out = []
    for x in named:
        rows = _named_rows(x["name"], cands)
        if not rows:
            continue
        names = {n for r in rows for n in [r["name"], *(r.get("merged_from") or [])]} | {x["name"]}
        out.append({"name": x["name"], "word": x["word"],
                    "candidates": [{"name": r["name"], "outlook": r.get("outlook"), "facts": [f["id"] for f in _brought_facts(r, facts)]} for r in rows],
                    "this_year": any(_has_current(n, have) for n in names),
                    "obs": list(dict.fromkeys(i for r in rows for i in r.get("seasonal_obs_ids") or []))})
    return out or None


def _asked_place_md(doc, c):
    """資料の先頭の節「聞かれた場所」。"""
    A = c["named_place"]["section"]
    rows = {r["name"]: r for r in doc["candidates"]}
    fx = {f["id"]: f for f in doc["facts"]}
    L = [A["heading"], "", A["lead"], ""]
    for p in doc["asked_place"]:
        for x in p["candidates"]:
            if x["name"] in rows:
                L.append(_cand_md(rows[x["name"]]))
            L += [_fact_md(fx[i]) for i in x.get("facts") or [] if i in fx]
        if not p["this_year"]:
            L.append("- " + A["no_current"].format(place=p["name"]) + (A["obs_ref"].format(ids="・".join(p["obs"])) if p["obs"] else ""))
    return L + [""]


def _mountain_named_ranked(question, cond, cands, picks, workdir, c):
    """計画の順位(上限より下も含む全部)にある、質問の山の名所を、計画の行と同じ形で候補の末尾に足す。→ 計画の順位に無かった組。"""
    M = c.get("mountain_named_candidates") or {}
    targets = _mountain_targets(question, cond, cands, c)
    if not targets:
        return []
    p = Path(workdir) / "answer_plan.json"
    parts = _plan_parts(json.loads(p.read_text(encoding="utf-8"))) if p.exists() else []
    rest = []
    for ref, g in targets:
        hit = next(((r, sj) for eid in g for sj, rk, _pk, _ny in parts for r in rk
                    if isinstance(r, dict) and r.get("name") and r.get("id") == eid), None)
        if hit is None:
            rest.append((ref, g))
            continue
        row = _plan_row(hit[0], picks, hit[1])
        row[M["mark_key"]] = M["mark_value"]
        cands.append(row)
    return rest if not parts else []          # 計画の順位がある経路では、順位に無い名所を別の形で足さない


def _mountain_named_town(F, question, cond, cands, rest, c):
    """計画の順位を作らない経路(見どころなど)で、質問の山の名所を、市区町村の名所の行(basis: town)と同じ形で候補の末尾に足す。
    名所の市区町村の名所の一覧(guide_materials.town_spots)に同じ名前の件があるときだけ(例年の時期はその一覧のまま)。"""
    from . import guide_materials as GM
    M = c.get("mountain_named_candidates") or {}
    ix = _place_index()
    words = {ref: n for n, ref in ix["mountains"].items()}
    have = {r["name"] for r in cands}
    for ref, g in rest:
        for eid in g:
            e = ix["catalog"].get(eid) or ix["spots"].get(eid) or {}
            city = (e.get("tags") or {}).get("city") or e.get("city")
            hit = next((s for part in GM._city_parts(city) for s in _subject_spots(GM.town_spots(part, cond.get("origin")), cond, c)
                        if s["name"] == e.get("name")), None)
            if hit is None or hit["name"] in have:
                continue
            where = re.split(r"[(（]", words.get(ref) or "")[0].strip()
            row = _add_town_spot(F, hit, have, cands, where, c)
            if row is not None:
                row[PLACE_SRC_KEY] = eid
                row[M["mark_key"]] = M["mark_value"]
            break


def _subject_spots(spots, cond, c):
    """段階80 の追記2: 市区町村の名所を、質問の対象(紅葉・花・野鳥。既定の全部のときは絞らない)と、聞かれた種の名前で絞る。"""
    from . import ask
    from . import guide_materials as GM
    T = c["town_candidates"]
    subs = set(cond.get("subjects") or [])
    if subs and subs != set(ask.load_policy()["default_subjects"]):
        spots = [s for s in spots if T["subject_of"].get(s.get("subject")) in subs]
    sps = GM.species_names(cond.get("question") or "")
    if sps:
        from . import season_place as SP
        sps = sps + [m for g in sps for m in SP.group_members().get(g, []) if m not in sps]   # 2026-12-16: 仲間の語(カモ)はデータにあるカモの種でも当てる
        spots = [s for s in spots if species_hit(sps, " ".join([s["name"], *(s.get("kinds") or [])]), c)]
    return spots


def _question_areas(question, cond):
    """段階80 の追記3(本人の判断 2026-11-11): 質問に挙げたエリア(「秩父」「日光」「伊豆」「富士」、「〜のエリア」の形の area_names)→ エリアの一覧。
    出発地として挙げた名前(「秩父から」「秩父発」)は除く(出発地の質問は今までどおり)。"""
    from . import areas as AR
    if cond.get("area_names"):
        return [a for a in (AR.resolve(n) for n in cond["area_names"]) if a and a.get("cities")]
    a, n = AR.find_in(question)
    if not a or not a.get("cities") or OR.mentions_as_origin(question, n):
        return []
    return [a]


def _in_areas(r, areas):
    """候補がエリアの内か(市区町村が一致、または名所の辞書の座標がエリアの半径の内。areas.members と同じ)。"""
    from . import areas as AR
    from . import guide_materials as GM
    info = GM.place_info(r["name"])
    row = {"city": r.get("city") or info.get("city"), "point": r.get("point") or info.get("point")}
    return any(AR.members(a, [row]) or GM.in_town(r["name"], row["city"], list(a["cities"])) for a in areas)


def _tentative_targets(question, towns, label, cands, targets, c):
    """段階80 の追記2(本人の判断 2026-11-11): 市区町村(地域)の候補が、検索で集めた仮の名所だけ(か 0 件)なら、公式ページを調べる対象にする。
    公式で確かめて記録すると、その名所は仮でなくなる(guide_materials.town_spots)。"""
    from . import guide_materials as GM
    T = c["town_candidates"]
    if any(T["tentative_label"] not in (r.get("reasons") or []) for r in cands):
        return []
    where = label or "・".join(towns)
    if any(t.get("where") == where for t in targets):
        return []
    why = (T["tentative_why"] if cands else T["none_why"]).format(where=where)
    return [{"what": "、".join(GM.species_names(question)) or None, "where": where, "why": why}]


def _main_name(name, city):
    """名前の主な部分(段階80 の追記5): 括弧の中・空白・「の」を除き、都道府県と市区町村の名前(末尾の 市・町・村・区 を除いた形も)が頭にあれば除き、
    種の別名(臘梅・蝋梅)を種の名前(ロウバイ)にそろえる。"""
    from . import guide_materials as GM
    from . import season_place as SP
    n = re.sub(r"[(（][^)）]*[)）]", "", name or "")
    n = re.sub(r"[\s・]", "", n)
    n = re.sub(r"^(東京都|北海道|(京都|大阪)府|.{2,3}県)", "", n)
    for part in GM._city_parts(city):
        for x in sorted({part, re.sub(r"(市|町|村|区)$", "", part)}, key=len, reverse=True):
            if len(x) >= 2 and n.startswith(x) and len(n) > len(x):
                n = n[len(x):]
                break
    for sp in SP.cfg()["species"]:
        for w in sorted(set(sp.get("words") or []) - {sp["name"]}, key=len, reverse=True):
            if len(w) >= 2:
                n = n.replace(w, sp["name"])
    return n.replace("の", "")


def _cand_species(r):
    from . import guide_materials as GM
    return frozenset(GM.species_names(r["name"]) + GM.species_names(r.get("theme") or ""))


def _months(text):
    """例年の時期の文 → 月の集合(「12月下旬〜2月下旬」「12/21〜2/28」→ {12, 1, 2})。月がなければ空。"""
    ms = [int(a or b) for a, b in re.findall(r"(\d{1,2})月|(\d{1,2})/\d{1,2}", text or "")]
    ms = [m for m in ms if 1 <= m <= 12]
    if not ms:
        return set()
    lo, hi = ms[0], ms[-1]
    return set(range(lo, hi + 1)) if lo <= hi else set(range(lo, 13)) | set(range(1, hi + 1))


def same_place(a, b, c=None):
    """段階80 の追記5(本人の判断 2026-11-12): 2 つの候補が同じ場所か。同じ市区町村・同じ種(種が分かること)で、
    両方に座標があれば merge_same.max_m 以内、なければ名前の主な部分が同じ。"""
    from . import catalog as CM
    from . import guide_materials as GM
    c = c or cfg()
    ca, cb = set(GM._city_parts(a.get("city"))), set(GM._city_parts(b.get("city")))
    if not ca or not (ca & cb):
        return False
    sa, sb = _cand_species(a), _cand_species(b)
    if not sa or sa != sb:
        return False
    pa = a.get("point") or GM.place_info(a["name"]).get("point")
    pb = b.get("point") or GM.place_info(b["name"]).get("point")
    if pa and pb and pa.get("lat") is not None and pb.get("lat") is not None:
        r = CM.load_policy()["range_limit"]["earth_radius_km"]
        return CM.distance_km(pa["lat"], pa["lon"], pb["lat"], pb["lon"], r) * 1000 <= c["merge_same"]["max_m"]
    ma, mb = _main_name(a["name"], a.get("city")), _main_name(b["name"], b.get("city"))
    return bool(ma) and ma == mb


def merge_same_candidates(cands, F, c):
    """名前の形が違う同じ場所の候補を 1 つにまとめる(段階80 の追記5)。→ (候補, まとめた組, まとめなかった組(事実の食い違い))。
    表に出す名前は公式の出典の事実を持つ候補の名前(なければ先の候補)。事実は両方の候補のものを残し、場所を表に出す名前にそろえる。
    例年の時期の月が重ならない事実の組は食い違いとしてまとめない。記録そのものは変えない。"""
    out, merges, conflicts, used = [], [], [], set()
    for i, r in enumerate(cands):
        if i in used:
            continue
        group = [i] + [j for j in range(i + 1, len(cands)) if j not in used and same_place(r, cands[j], c)]
        if len(group) == 1:
            out.append(r)
            continue
        names = [cands[j]["name"] for j in group]
        typ = {n: [_months(f["content"]) for f in F.rows if f.get("place") == n and f["kind"] == "typical"] for n in names}
        bad = [(x, y) for k, x in enumerate(names) for y in names[k + 1:]
               if typ[x] and typ[y] and not any(mx & my for mx in typ[x] for my in typ[y] if mx and my) and any(typ[x]) and any(typ[y])]
        if bad:
            conflicts.append({"names": names, "reason": c["merge_same"]["conflict_reason"]})
            out.append(r)
            continue
        used.update(group)
        official = [n for n in names if any(f.get("place") == n and f.get("source_class") == "official" for f in F.rows)]
        main = official[0] if official else names[0]
        keep = dict(cands[group[names.index(main)]])
        keep["merged_from"] = list(dict.fromkeys(list(keep.get("merged_from") or []) + [n for n in names if n != main]))
        for j in group:                                   # 種・理由・現況はまとめた候補のものも残す
            o = cands[j]
            keep["reasons"] = list(dict.fromkeys(list(keep.get("reasons") or []) + list(o.get("reasons") or [])))
            for k, v in o.items():
                if keep.get(k) in (None, "", []) and v not in (None, "", []):
                    keep[k] = v
        keep["chosen"] = any(cands[j].get("chosen") for j in group)
        for f in F.rows:
            if f.get("place") in names and f.get("place") != main:
                f["place"] = main
        merges.append({"name": main, "merged_from": keep["merged_from"]})
        out.append(keep)
    return out, merges, conflicts


# ---- コンシェル向けの項目(指示書 docs/brief-concierge-fields-instructions.md)----
# 候補の ID・座標・山の地点との結びつきと、資料を作った版。リポジトリに今あるデータから写すだけ(座標・ID を作らない・推測しない)。
# 資料の Markdown と決まり(rules)には出さない(JSON にだけ入れる)。候補の選び方・順位・距離は変えない。

PLACE_SRC_KEY = "_place_src"                      # 候補の行に一時的に持たせる、計画の行の id(資料に出す前に外す)
PLACE_KEYS = ("place_id", "lat", "lon", "coord_source", "coord_precision", "mountain_site_ref")


def _place_index():
    """→ {catalog: {id: 件}, spots: {id: 件}, mountains: {山の名前: sites.yaml の site_ref}, coarse: {対象: 位置の粗さ}}。
    名所カタログ(例を除く)・観察の名所・山の地点(sites.yaml)と、観察の名所の座標を丸める対象ごとの粗さ(_coarse_precisions)。"""
    from .paths import CATALOG_DIR, SITES_PATH
    cat, spots, mountains = {}, {}, {}
    for p in sorted(Path(CATALOG_DIR).glob("*.yaml")):
        if p.name == "policy.yaml":
            continue
        try:
            doc = yamlcache.load(p) or {}
        except (OSError, ValueError):
            continue
        for e in doc.get("entries") or []:
            if isinstance(e, dict) and e.get("id") and not e.get("example"):
                cat.setdefault(e["id"], e)
    try:
        sp = yamlcache.load(DATA_FILES_DIR / "observations" / "spots.yaml") or {}
    except (OSError, ValueError):
        sp = {}
    for e in sp.get("spots") or []:
        if isinstance(e, dict) and e.get("id"):
            spots.setdefault(e["id"], e)
    try:
        sites = (yamlcache.load(SITES_PATH) or {}).get("sites") or []
    except (OSError, ValueError):
        sites = []
    for st in sites:
        if isinstance(st, dict) and st.get("name") and st.get("site_ref"):
            mountains.setdefault(st["name"], st["site_ref"])
    return {"catalog": cat, "spots": spots, "mountains": mountains, "coarse": _coarse_precisions()}


def _coarse_precisions():
    """→ {対象: 位置の粗さ}。concierge_fields.spot_coords_coarsen_subjects の対象だけ。粗さはプロファイルの care.location_precision
    (提案の出力と同じ proposals.coarse_precision で決める)。プロファイル・方針が読めない対象は入れない(= その対象の観察の名所の座標は出さない)。"""
    from . import catalog as catalog_mod
    from .profiles import load_profiles
    from .proposals import coarse_precision
    try:
        profiles, pol = load_profiles(), catalog_mod.load_policy()
    except Exception:        # 読めなければ丸められないので、座標を出さない側にする(絶対ルール 7)
        return {}
    out = {}
    for sj in cfg()["concierge_fields"]["spot_coords_coarsen_subjects"]:
        prec = coarse_precision(None, profiles[sj], pol) if sj in profiles else None
        if prec:
            out[sj] = prec
    return out


def _point(pt):
    pt = pt if isinstance(pt, dict) else {}
    return (pt["lat"], pt["lon"]) if pt.get("lat") is not None and pt.get("lon") is not None else None


def _coarsened(pt, prec):
    """座標を位置の粗さに丸める(提案の出力と同じ engine.round_coord)。粗さが分からない・丸める桁が決まっていなければ None(元の値を出さない)。"""
    from .engine import COORD_DECIMALS, round_coord
    if not pt or prec not in COORD_DECIMALS:
        return None
    return round_coord(float(pt[0]), prec), round_coord(float(pt[1]), prec)


def _place_of(r, ix, c):
    """候補の 1 件 → {place_id, lat, lon, coord_source, coord_precision, mountain_site_ref}。元のデータに無いものは None。
    計画の行の id: 名所カタログの件ならその point、観察の名所なら catalog_ref の件の point → その名所の point(出典の書かれたものだけ)の順。
    野鳥の観察の名所(spot_coords_coarsen_subjects)の座標(出典の書かれた point か bird_range)は、プロファイルの位置の粗さに丸めて出す
    (丸める前の値は資料に入れない。絶対ルール 7)。coord_precision は元のデータに書かれた細かさ(カタログの location_precision)か丸めた粗さで、
    書かれていなければ None(推測しない)。
    山の地点 mountain_site_ref: カタログの件の site_ref か、観察の名所の mountain_site_ref(2026-11-27)。
    それが無ければ種の名所の mountain_site(段階84 第1部 A)。山の座標を名所の座標にしない。"""
    K = c["concierge_fields"]
    out = dict.fromkeys(PLACE_KEYS)
    sid = r.get(PLACE_SRC_KEY)
    e = ix["catalog"].get(sid) if sid else None
    s = ix["spots"].get(sid) if sid and not e else None
    pt, src, prec = None, None, None
    if e:
        out["place_id"] = K["place_id_prefix"] + sid
        pt, src, prec = _point(e.get("point")), K["coord_source"]["catalog"], e.get("location_precision")
        ref = e.get("site_ref")                                            # カタログの項目名は site_ref のまま
        if isinstance(ref, str) and ref.startswith(K["mountain_site_ref_prefix"]):
            out["mountain_site_ref"] = ref
    elif s:
        out["place_id"] = K["place_id_prefix"] + sid
        ce = ix["catalog"].get(s.get("catalog_ref")) if s.get("catalog_ref") else None
        # 山の地点: 観察の名所の mountain_site_ref(資料の候補を作るときだけ読む項目)。sites.yaml にある山だけ。
        # catalog_ref の件の site_ref は借りない(結びつきは本人が決めた件だけ。2026-11-27 の報告書の決めてほしいこと 1)
        ref = s.get("mountain_site_ref")
        if isinstance(ref, str) and ref.startswith(K["mountain_site_ref_prefix"]) and ref in ix["mountains"].values():
            out["mountain_site_ref"] = ref
        if ce and _point(ce.get("point")):
            pt, src, prec = _point(ce.get("point")), K["coord_source"]["catalog_ref"], ce.get("location_precision")
        elif s.get("subject") in K["spot_coords_coarsen_subjects"]:
            raw = next((_point(x) for x in (s.get("point"), s.get("bird_range")) if _point(x) and x.get("source")), None)
            prec = ix["coarse"].get(s.get("subject"))
            pt, src = _coarsened(raw, prec), K["coord_source"]["spot_coarsened"]      # 丸められなければ None(座標を出さない)
        elif _point(s.get("point")) and (s.get("point") or {}).get("source"):
            pt, src = _point(s.get("point")), K["coord_source"]["spot"]          # 出典(source)の書かれた座標だけ(市町村の代表点かもしれない値を写さない)
    if pt:
        out["lat"], out["lon"], out["coord_source"] = pt[0], pt[1], src
        out["coord_precision"] = prec or None
    if r.get("mountain_site") and not out["mountain_site_ref"]:
        out["mountain_site_ref"] = ix["mountains"].get(r["mountain_site"])
    return out


def place_fields_before_merge(cands, c):
    """候補をまとめる前に、名前ごとのコンシェル向けの項目を決める(まとめると、まとめた候補の空の項目が埋まるので先に)。→ {名前: 項目}"""
    ix = _place_index()
    return {r["name"]: _place_of(r, ix, c) for r in cands if r.get("name")}


def _same_place_id(r, ix, c):
    """計画の行の id が無い候補(種の名所・例年の目安)→ 名前・都道府県・対象がちょうど同じで、座標を出せる名所の id。1 つに決まらなければ None。
    カタログを先に見て、無ければ観察の名所を見る。名前の一部が同じだけのものは当てない(推測しない)。"""
    of = c["town_candidates"]["subject_of"]
    if not (r.get("name") and r.get("prefecture") and r.get("subject")):
        return None
    for part in ("catalog", "spots"):
        hit = []
        for sid, e in ix[part].items():
            pref = e.get("prefecture") or (e.get("tags") or {}).get("prefecture")
            subjects = {of.get(s) for s in (e.get("subjects") or [e.get("subject")])}
            if e.get("name") == r["name"] and pref == r["prefecture"] and r["subject"] in subjects and e.get("status") != "retired" \
                    and _place_of({PLACE_SRC_KEY: sid}, ix, c)["lat"] is not None:
                hit.append(sid)
        if hit:
            return hit[0] if len(hit) == 1 else None
    return None


def fill_places_by_name(cands, c):
    """まとめたあとも ID の無い候補に、同じ名所(_same_place_id)の ID と座標を足す。ID・座標のある候補と、ID が食い違った候補は変えない。"""
    ix = _place_index()
    for r in cands:
        if r.get("place_id") or r.get("merged_from"):
            continue
        sid = _same_place_id(r, ix, c)
        if sid:
            ref = r.get("mountain_site_ref")
            r.update(_place_of({PLACE_SRC_KEY: sid}, ix, c))
            r["mountain_site_ref"] = ref
            continue
        coarse = c["concierge_fields"]["spot_coords_coarsen_subjects"]
        own = next((x for x in c["concierge_fields"].get("place_points") or []
                    if (x["name"], x["prefecture"]) == (r.get("name"), r.get("prefecture"))), None)
        if own and r.get("subject") and r["subject"] not in coarse and r.get("lat") is None:
            r.update(lat=own["lat"], lon=own["lon"], coord_source=c["concierge_fields"]["coord_source"]["place_table"])       # 件の無い場所の表(2026-12-26)
            continue
        pt = next((x for x in c["concierge_fields"].get("bird_points") or []
                   if (x["name"], x["prefecture"]) == (r.get("name"), r.get("prefecture"))), None)
        if pt and r.get("subject") in c["concierge_fields"]["spot_coords_coarsen_subjects"] and r.get("lat") is None:
            r.update(lat=pt["lat"], lon=pt["lon"], coord_source=c["concierge_fields"]["coord_source"]["spot_coarsened"],
                     coord_precision=pt["precision"])       # 野鳥の場所の表(丸めた値だけが書いてある)


def add_missing_place_fields(cands, c):
    """あとから足した候補(手元の今年の現況だけから足した名所)にも、コンシェル向けの項目をほかの候補と同じだけ持たせる(2026-12-17)。→ 足した候補の数。
    項目が無い候補だけ。まず fill_places_by_name(名前・都道府県・対象が同じ名所の ID・座標)、それでも座標が無ければ、名前と都道府県が
    ちょうど同じ別の対象の名所カタログの件の座標だけを写す(ID は対象が違うので入れない)。野鳥(位置を丸める対象)の候補・件には使わない。"""
    added = [r for r in cands if any(k not in r for k in PLACE_KEYS)]
    if not added:
        return 0
    for r in added:
        r.pop(PLACE_SRC_KEY, None)
        for k in PLACE_KEYS:
            r.setdefault(k, None)
    fill_places_by_name(added, c)
    K, catalog = c["concierge_fields"], _place_index()["catalog"]
    coarse = set(K["spot_coords_coarsen_subjects"])
    for r in added:
        if r["lat"] is not None or r["place_id"] or r.get("subject") in coarse or not r.get("prefecture"):
            continue
        hit = [e for e in catalog.values()
               if e.get("name") == r["name"] and (e.get("tags") or {}).get("prefecture") == r["prefecture"] and e.get("status") != "retired"
               and _point(e.get("point")) and not coarse & set(e.get("subjects") or [])]
        if len(hit) == 1:
            r["lat"], r["lon"] = _point(hit[0]["point"])
            r["coord_source"], r["coord_precision"] = K["coord_source"]["catalog"], hit[0].get("location_precision")
    return len(added)


def fill_missing_distances(cands, origin, c):
    """座標(lat・lon)があるのに距離の無い候補に、その座標から直線の距離を出す(2026-12-18 長時間の作業 L3。仮)。→ 出した数。
    あとから足した候補(箱根美術館など)は、距離を出したあとで add_missing_place_fields が座標を写すので、「距離は未計算」のままだった。
    位置を丸める対象(野鳥)は使わない。"""
    from . import guide_materials as GM
    coarse = set(c["concierge_fields"]["spot_coords_coarsen_subjects"])
    n = 0
    for r in cands:
        if r.get("distance_km") is not None or r.get("lat") is None or r.get("lon") is None or r.get("subject") in coarse:
            continue
        km, label = GM.distance_text(r["name"], None, origin, prefecture=r.get("prefecture"), city=r.get("city"), c=c,
                                     point={"lat": r["lat"], "lon": r["lon"]})
        if km is not None:
            r["distance_km"], r["distance_text"] = km, label
            n += 1
    return n


def lower_past_leaves(cands, cond, now, c):
    """時期を過ぎた紅葉の候補を並びのうしろへ下げる(外さない。guide_mode.yaml の far_past_leaves)。→ 下げた数。
    先の期間(初日が min_days_ahead 日以上先)は、見込みが「過ぎている」ものと、見込みが分からず現況が stale_days 日以上前のもの。
    近い期間(今週末など)は、見込みによらず、現況の日付が near_stale_days 日以上前のものだけ(本人の決定 2026-12-17)。
    下げた候補には out_of_season: true と理由を付け、「選んだ」を外す。点数と順位の数字は変えない。"""
    L = c.get("far_past_leaves")
    days = [date.fromisoformat(str(x)[:10]) for p in cond.get("periods") or [] for x in p or []]
    if not L or not days:
        return 0
    near = (min(days) - now.date()).days < L["min_days_ahead"]["value"]

    def older(r, key):
        cur = r.get("current_date")
        return bool(cur) and (min(days) - date.fromisoformat(str(cur)[:10])).days >= L[key]["value"]

    def past(r):
        if r.get("subject") not in L["subjects"] or r.get("basis") != "current":
            return False
        if near:
            return older(r, "near_stale_days")
        if r.get("outlook") in L["past_outlooks"]:
            return True
        return (r.get("outlook") is None or r["outlook"] in L["unknown_outlooks"]) and older(r, "stale_days")
    low = [r for r in cands if past(r)]
    if not low or len(low) == len(cands):
        return 0
    for r in low:
        # 2026-12-18(L2・8-2。本人の承認): 現況が古いために下げたもの(近い期間のすべてと、先の期間で見込みが分からないもの)は「今年の様子の情報が古い」
        why = L["reason"] if not near and r.get("outlook") in L["past_outlooks"] else L.get("reason_stale", L["reason"])
        r.update(out_of_season=True, chosen=False)
        if r.get("rank") is not None:
            r["not_chosen_reason"] = why
        else:
            r["reasons"] = list(dict.fromkeys([*(r.get("reasons") or []), why]))
    cands[:] = [r for r in cands if not r.get("out_of_season")] + low
    return len(low)


def _one_distance(rows, cands):
    """「名所(都県市区町村) 約4km」の形の事実の行の距離を、候補の距離に合わせる(市区町村の代表点から測った値が残らないように)。
    その形の行だけ。出典の文の中の距離(「駅から約4km」など)は変えない。候補に距離が無ければ変えない。"""
    km = {r["name"]: r["distance_km"] for r in cands if r.get("name") and r.get("distance_km") is not None}
    for f in rows:
        name = f.get("place")
        if name in km and isinstance(f.get("content"), str):
            f["content"] = re.sub(rf"^({re.escape(name)}\([^()]*\) 約)\d+(?=km)", lambda m: m.group(1) + str(int(round(km[name]))), f["content"])


def attach_place_fields(cands, merges, pre, c):
    """まとめたあとの候補に項目を足す。まとめた候補は、元の候補の place_id が 1 つにそろえばそれを使い、食い違えばすべて None にする。
    まとめた記録(candidate_merges の 1 件)には、項目を写した元の名前(place_from)と、食い違い(place_conflict)を残す。"""
    K = c["concierge_fields"]
    by_main = {m["name"]: m for m in merges}
    for r in cands:
        r.pop(PLACE_SRC_KEY, None)
        names = [r["name"]] + list(r.get("merged_from") or [])
        rows = [(n, pre.get(n) or dict.fromkeys(PLACE_KEYS)) for n in names]
        m = by_main.get(r["name"]) if r.get("merged_from") else None
        with_id = [(n, p) for n, p in rows if p["place_id"]]
        with_ref = [(n, p) for n, p in rows if p["mountain_site_ref"]]
        if len({p["place_id"] for _n, p in with_id}) > 1 or len({p["mountain_site_ref"] for _n, p in with_ref}) > 1:
            r.update(dict.fromkeys(PLACE_KEYS))
            if m is not None:
                m["place_from"] = None
                m["place_conflict"] = {"members": [{"name": n, "place_id": p["place_id"], "mountain_site_ref": p["mountain_site_ref"]} for n, p in rows],
                                       "reason": K["merge_conflict_reason"]}
            continue
        out = dict(with_id[0][1]) if with_id else dict.fromkeys(PLACE_KEYS)
        out["mountain_site_ref"] = with_ref[0][1]["mountain_site_ref"] if with_ref else None
        r.update(out)
        if m is not None:
            m["place_from"] = (with_id or with_ref)[0][0] if (with_id or with_ref) else None


def _git_state(run=None):
    """→ (commit 40 桁 か None, 追跡中のファイルに未 commit の変更があるか か None)。このパッケージのリポジトリ(.git があるとき)だけを見る。
    git は引数の配列で呼ぶ(シェルを介さない)。読めなければ None。テスト(BIYORI_UNDER_TEST=1)では run を渡したときだけ git を呼ぶ。"""
    import os
    import subprocess
    if run is None:
        if os.environ.get("BIYORI_UNDER_TEST") == "1":
            return None, None
        run = subprocess.run
    pkg = Path(__file__).resolve().parent
    G = cfg()["concierge_fields"]["git"]

    def git(*args):
        try:
            p = run(["git", "-C", str(pkg), "--no-optional-locks", *args], capture_output=True, text=True, encoding="utf-8", timeout=G["timeout_s"])
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        return p.stdout if getattr(p, "returncode", 1) == 0 and isinstance(p.stdout, str) else None
    top = (git("rev-parse", "--show-toplevel") or "").strip()
    try:
        own = bool(top) and (Path(top).resolve() / pkg.name) == pkg
    except (OSError, ValueError):
        own = False
    if not own:
        return None, None                                  # 実行用のコピーなど(パッケージがリポジトリの直下にない。別のリポジトリの commit を拾わない)
    head = (git("rev-parse", "HEAD") or "").strip()
    commit = head if re.fullmatch(r"[0-9a-f]{40}", head) else None
    st = git("status", "--porcelain", "--untracked-files=no")
    return commit, (None if st is None else bool(st.strip()))


def _wall_clock(now=None):
    """資料を作った時刻(パソコンの時計。オフセットつき)。--now(資料の基準の時刻)とは別。
    テスト専用の時計(sources.test_clock_enabled。tests/nonet.py だけが有効にする)のときは、渡された now を使う(同じ質問・同じ now の資料が同じになるテストのため)。"""
    from . import sources as S
    if now is not None and S.test_clock_enabled():
        return now
    return S.clock_now()


def generator_info(now=None):
    """資料を作った版: {name, version, commit, dirty, generated_at}。資料の id の計算には入れない。"""
    from . import __version__
    commit, dirty = _git_state()
    return {"name": cfg()["concierge_fields"]["generator_name"], "version": __version__, "commit": commit, "dirty": dirty,
            "generated_at": _wall_clock(now).isoformat()}


def _ledger_pending(url):
    """台帳で承認待ちの情報源のページか(情報源の URL の範囲で判定する。observations._ledger_gated と同じ。段階80 D)。"""
    from . import observations as O
    try:
        return O.ledger_status_in_range(url) == "pending"
    except (OSError, ValueError, KeyError):
        return False


def _usable_url(url, pending):
    from . import publisher as P
    if not url:
        return True
    if url in pending:
        return False
    return not P.unused_source(url, state=True)


def _source_class(url, given=None):
    """発行元の区分。URL があれば、ホストだけで決める(記録ごとの区分の違いで、同じ発行元が答えによって分かれないように。段階77)。
    公式: 町・市・県・国のページ・当事者のサイト(publisher.shows_official)、台帳・施設・行事の一覧で class: official のホスト、
    承認済みの情報源のホスト、guide_mode.yaml の official_hosts。URL がなければ渡された区分。"""
    from . import publisher as P
    if not url:
        return given if given in ("official", "secondary", "user") else None     # user: 利用者が現地で確認した記録(指示書 current-status 第 3 部)
    host_names()
    if P.host_of(url) in _approved_hosts():
        return "official"
    if url and (P.shows_official(url) or P.host_of(url) in _OFFICIAL_HOSTS or P.host_of(url) in set(cfg().get("official_hosts") or [])):
        return "official"
    return "secondary" if url else None


def _plan_policy():
    from . import answer_plan as AP
    return AP.load_policy()


class _Facts:
    def __init__(self, c, pending):
        self.c, self.pending, self.rows, self.keys = c, pending, [], set()

    def _next_no(self):
        """次の事実の番号。途中で事実を外したあと(施設の古い現況など)に足しても、番号が重ならないように、今ある番号の最大 + 1。"""
        nos = [int(r["id"][1:]) for r in self.rows if str(r.get("id") or "")[1:].isdigit()]
        return max(nos, default=0) + 1

    def add(self, kind, content, *, place=None, source=None, url=None, source_class=None, observed=None, read_at=None, extra=None):
        content = seireki(re.sub(r"\s+", " ", (content or "").strip()))
        if not content or not _usable_url(url, self.pending):
            return None
        if kind == "current" and url and _ledger_pending(url) and _source_class(url, source_class) == "official":   # 段階78 第1部 7: 承認待ちの一覧の下の記事(/hanadayori/76765/ など。observations._ledger_gated と同じ)
            return None
        if url or source:
            from . import guide_materials as GM
            source = GM.source_name(url, source, prefecture=(extra or {}).get("_pref"), city=(extra or {}).get("_city")) or (
                None if source and GM._HOSTISH.match(str(source)) else source)
        if extra:
            extra = {k: v for k, v in extra.items() if not k.startswith("_")} or None
        key = (kind, content, url)
        if key in self.keys:
            return None
        self.keys.add(key)
        v = values(content + " " + " ".join(str(x) for x in (extra or {}).values() if x), self.c)
        row = {"id": f"F{self._next_no():03d}", "kind": kind, "kind_label": self.c["kinds"][kind], "place": place, "content": content,
               "values": v, "source": source, "source_class": _source_class(url, source_class), "url": url,
               "observed": observed, "read_at": read_at}
        if extra:
            row["fields"] = extra
        self.rows.append(row)
        return row


def _event_key(ev):
    """同じ行事かを見る鍵: 「第N回」と、終わりの括弧の年を外した名前 + 期間。"""
    name = unicodedata.normalize("NFKC", str(ev.get("name") or ""))
    name = re.sub(r"\((?:20\d\d)[^()]*\)$", "", re.sub(r"第\s*\d+\s*回", "", name).strip())
    return re.sub(r"\s+", "", name), str(ev.get("start") or ""), str(ev.get("end") or "")


def _one_per_event(events):
    """2026-12-27(1-4-4): 名所のカタログと記録から来た、同じ行事の似た名前の行(「第83回熱海梅園梅まつり」と「…(2027)」)を 1 行にまとめる。
    期間がちょうど同じものだけ。残すのは出典の名前のある方、次に「第N回」のある方、次に先の方。データは変えない。"""
    out, at = [], {}
    for ev in events:
        k = _event_key(ev) if isinstance(ev, dict) and ev.get("name") and ev.get("start") and ev.get("end") else None
        if k is None or not k[0] or k not in at:
            if k and k[0]:
                at[k] = len(out)
            out.append(ev)
            continue
        old = out[at[k]]
        if (bool(ev.get("publisher")), "第" in ev["name"]) > (bool(old.get("publisher")), "第" in old["name"]):
            out[at[k]] = ev
    return out


def _candidate_facts(F, c_row, pick=None, subject=None):
    """subject: 候補の対象。今年の現況の事実に書く(ページの段が、同じ場所の別の対象の記録と混ぜないため。2026-12-26)。"""
    name = c_row.get("name")
    cur = c_row.get("current") or {}
    from .answer_plan import has_state_record, has_state_text
    if has_state_text(cur) or has_state_record(c_row):                # 2026-12-25: 原文も日付も無い「状態不明」(行事・施設だけの記録)を「今年の現況」にしない
        md = _md(cur.get("state_date"))
        from . import current_status as CS
        st = (cur.get("display") or cur.get("state_raw") or cur.get("state")) + CS.post_mark(cur)
        where = f"{name}({cur['part']})" if cur.get("part") else name      # 場所を分けた記録は、その場所のことだけを書く
        fr = F.add("current", f"{where}: {st}({md}時点、{cur.get('publisher')})" if md else          # 段階79 第1部 5: 日付のない発信は、いつの記録か分からないと書く
              F.c["current_undated"].format(name=where, state=st, publisher=cur.get("publisher")),
              place=name, source=cur.get("publisher"), url=cur.get("url"), source_class=cur.get("source_class"),
              observed=cur.get("state_date"), read_at=cur.get("read_at"),
              extra={"state": cur.get("state_raw") or cur.get("state"), "state_norm": cur.get("state"),
                     "freshness": cur.get("freshness_label"), **({"part": cur["part"]} if cur.get("part") else {})})
        if fr is not None and subject:
            fr["subject"] = subject
    for t in c_row.get("typical") or []:
        if t.get("text"):
            F.add("typical", f"{name}: 例年 {t.get('text_thirds') or t['text']}", place=name, source=t.get("publisher"), url=t.get("url"),   # 段階81 第1部 1: 旬で書く
                  source_class=t.get("source_class"), extra={"year": t.get("year")})
    for fe in (pick or {}).get("festivals") or c_row.get("festivals") or []:
        if isinstance(fe, dict) and fe.get("name"):
            body = "。".join(x for x in (fe.get("period_line"), fe.get("lightup_line")) if x)
            F.add("event", f"{name}: {fe['name']}" + (f"({body})" if body else ""), place=name, source=fe.get("publisher"),
                  url=fe.get("url"), source_class=fe.get("source_class"))
    for ev in _one_per_event(c_row.get("events") or []):
        if isinstance(ev, dict):
            txt = "・".join(str(ev[k]) for k in ("name", "period", "text", "start", "end") if ev.get(k))
            F.add("event", f"{name}: {txt}", place=name, source=ev.get("publisher"), url=ev.get("url"), source_class=ev.get("source_class"))
    for p in (c_row.get("practical") or []) + (c_row.get("notices") or []):
        if isinstance(p, dict):
            txt = p.get("text") or p.get("line") or p.get("value")
            kind = "safety" if has_any(F.c["closure_words"], txt or "") else "facility"
            F.add(kind, f"{name}: {txt}", place=name, source=p.get("publisher"), url=p.get("url"), source_class=p.get("source_class"))
        elif isinstance(p, str):
            F.add("facility", f"{name}: {p}", place=name)
    for k in ("hours", "closed"):
        v = c_row.get(k)
        if isinstance(v, dict) and (v.get("text") or v.get("line")):
            lead = "休園日は" if k == "closed" and not v.get("facility") and not v.get("line") and "休園" not in v["text"] and "休館" not in v["text"] and "当面の間" not in v["text"] else ""      # 2026-12-26: 日付だけの事実(「12月26日～31日」)でも、休みの日だと分かるように
            from . import closures as K
            F.add("facility", f"{name}: {lead}{(K.describe(v) if v.get('monthly') else v.get('text')) or v.get('line')}", place=name, source=v.get("publisher"), url=v.get("url"))
        elif isinstance(v, str) and v:
            F.add("facility", f"{name}: {v}", place=name)


def _line_kind(line, c):
    if has_any(c.get("not_current_words") or [], line):
        return "typical"
    for r in c["line_kinds"]:
        if has_any(r["words"], line):
            return r["kind"]
    return "other"


def _perishable(line, c):
    v = values(line, c)
    return any(v[k] for k in ("dates", "months", "times", "money", "phones", "states")) or has_any(c["event_words"] + c["closure_words"], line)


def split_body(text, heading):
    """答え → (本文の行, 出典の URL)。"""
    lines = (text or "").splitlines()
    i = next((k for k, l in enumerate(lines) if l.strip() == heading), len(lines))
    urls = [u for l in lines[i + 1:] for u in URL_RE.findall(l)]
    return lines[:i], urls


_HOSTS = None
_OFFICIAL_HOSTS = set()
_APPROVED = None


def _approved_hosts():
    """承認済みの情報源(台帳)のホスト。"""
    global _APPROVED
    if _APPROVED is None:
        from . import publisher as P
        from . import sources as S
        out = set()
        for p in sorted((DATA_FILES_DIR / "sources").glob("*.yaml")):
            if p.name == "policy.yaml":
                continue
            try:
                doc = yamlcache.load(p) or {}
            except (OSError, ValueError):
                continue
            for src in doc.get("sources") or []:
                if src.get("url") and S.is_approved(src) and src.get("publisher_kind") not in ("introduction", "secondary", "media"):
                    out.add(P.host_of(src["url"]))
        _APPROVED = out
    return _APPROVED


def host_names(env=None):
    """ホスト(複数の公園が使うホストは、ホストと公園の道筋。publisher.site_key) → 発行元・施設の名前(台帳・施設・行事・名所の一覧と、
    データ置き場の観察の記録から)。答えの行に URL を結びつけるため。"""
    global _HOSTS
    if _HOSTS is not None:
        return _HOSTS
    from . import publisher as P
    out = {}

    def walk(o):
        if isinstance(o, dict):
            us = [v for k, v in o.items() if isinstance(k, str) and k.endswith("url") and isinstance(v, str) and v.startswith("http")]
            for u in us:
                h = P.host_of(u)
                if o.get("class") == "official" or o.get("source_class") == "official":
                    _OFFICIAL_HOSTS.add(h)
                for k in ("publisher", "facility", "name", "organizer", "operator"):
                    v = o.get(k)
                    if isinstance(v, str) and len(v) >= 3 and not re.fullmatch(r"[a-z0-9_-]+", v):
                        out.setdefault(P.site_key(u), set()).add(v)      # 複数の公園が使うホストの名前は、公園ごと
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for rel in ("facility_events/events.yaml", "visitor_centers/centers.yaml", "observations/spots.yaml", "observations/festivals.yaml"):
        try:
            walk(yamlcache.load(DATA_FILES_DIR / rel))
        except (OSError, ValueError):
            pass
    for p in sorted((DATA_FILES_DIR / "sources").glob("*.yaml")):
        try:
            walk(yamlcache.load(p))
        except (OSError, ValueError):
            pass
    for p in sorted(data_path("observations", env).glob("*.jsonl")) if data_path("observations", env).exists() else []:
        try:
            for l in p.read_text(encoding="utf-8").splitlines():
                try:
                    walk(json.loads(l))
                except ValueError:
                    continue
        except OSError:
            pass
    try:                                                  # 知識カードの出典(発行元の名前と URL)
        from . import knowledge as K
        walk([r.get("source") for r in K.load(env)])
    except (OSError, ValueError):
        pass
    _HOSTS = out
    return out


def _official_name(name, c):
    return bool(name) and bool(re.search(c.get("official_name_re") or r"$^", name))


def _plan_facts(F, work, cands, picks, extra):
    """計画の作業フォルダの facts.json → 候補の事実(F に足す)。→ 発行元の名前 → URL。"""
    fpath = Path(work) / "facts.json"
    known_pubs = {}
    if not fpath.exists():
        return known_pubs
    facts_doc = json.loads(fpath.read_text(encoding="utf-8"))
    by, sj_of = {}, {}
    for sj, sub in (facts_doc.get("subjects") or {}).items():
        for cr in sub.get("candidates") or []:
            by.setdefault(cr["name"], cr)
            sj_of.setdefault(cr["name"], sj)
            cur = cr.get("current") or {}
            if cur.get("publisher") and cur.get("url"):
                known_pubs.setdefault(cur["publisher"], cur["url"])
    names = [r["name"] for r in cands] + list((extra or {}).get("no_this_year") or [])
    from . import answer_plan as AP
    sjs = (AP.load_policy().get("event_only") or {}).get("subjects") or []      # 2026-12-25: 名所のおすすめから外した「行事の案内だけ」の場所も、行事の事実(対象者・申し込み)は残す
    names += [cr["name"] for sj in sjs for cr in ((facts_doc.get("subjects") or {}).get(sj) or {}).get("candidates") or []
              if cr["name"] not in names and AP.event_only(cr)]
    for name in names:
        if name in by:
            _candidate_facts(F, by[name], picks.get(name), sj_of.get(name))
    return known_pubs


def _area_plan(F, question, cond, now, env, work, c, clock, obs_kw, known_pubs):
    """段階78 第2部 1: エリア・山域を聞く質問(見どころの経路)で、そのエリアの名所の計画(紅葉・花・野鳥の今年の現況と例年の時期)を作り、
    候補と事実を足す。→ 候補の行。"""
    from . import answer_run as AR
    ds = (cond.get("periods") or [[]])[0]
    try:
        d = date.fromisoformat(ds[0])
        when = f"{d.month}月{d.day}日"
    except (IndexError, TypeError, ValueError):
        when = "今週末"
    area = (cond.get("area_names") or [""])[0]
    sub = Path(work) / "area"
    try:
        AR.run(c["area_plan_question"].format(date=when, area=area), now=now, env=env, workdir=sub, quiet=True, clock=clock, obs_kw=obs_kw)
    except (OSError, ValueError, KeyError, TypeError):
        return []
    rows, picks, extra = _candidates(sub, c)
    rows = rows[: c["area_plan_max"]]
    known_pubs.update(_plan_facts(F, sub, rows, picks, {"no_this_year": []}))
    for r in rows:
        r["reasons"] = list(r.get("reasons") or []) + [f"{area}の名所"]
    return rows


def _species_facts(F, sprows, cands, cond, c):
    """種の名所の一覧 → 候補(例年の目安)と事実。"""
    from . import guide_materials as GM
    R = c["species_rows"]
    have = {r["name"] for r in cands}
    for r in sprows:
        loc = f"{r.get('prefecture') or ''}{r.get('city') or ''}"
        kinds = "・".join(r.get("kinds") or [])
        if r.get("season") in (c["research"].get("year_round_words") or []):     # 段階82 第3部 1: 季節のない名所
            body = f"{r['name']}({loc}): {r['species']}は{r['season']}(季節を問わない見どころ)"
            for k, lab in (("notice", "見どころ"), ("best_conditions", "特によいとされる条件")):
                if r.get(k):
                    body += f"。{lab}: {r[k]}"
        elif r.get("season"):
            body = f"{r['name']}({loc}): {r['species']}の例年の時期 {r['season']}" + (f"(見られる種: {kinds})" if kinds else "")
        else:
            body = f"{r['name']}({loc}): {r['species']}" + (f"(見られる種: {kinds})" if kinds else "") + "。例年の時期の記載なし"
        if r.get("note"):
            body += f"。{r['note']}"
        F.add("typical", body, place=r["name"], source=r.get("publisher"), url=r.get("url"),
              source_class="official" if r.get("official") else ("secondary" if r.get("url") else None),
              extra={"_pref": r.get("prefecture"), "_city": r.get("city")})
        sec = r.get("secondary_season")
        if sec:                                            # 段階82 の続き(本人の判断 2026-11-13 の 2): 公式より長い紹介サイトの時期は、区別して公式のあとに
            F.add("typical", R["secondary_line"].format(name=r["name"], loc=loc, species=r["species"], season=sec["season"]), place=r["name"],
                  source=sec.get("publisher"), url=sec.get("url"), source_class="secondary", extra={"_pref": r.get("prefecture"), "_city": r.get("city")})
        for ev in r.get("annual_events") or []:            # 段階85 第3部: 公式の「毎年」の行事の期間(例年の見頃ではない。時期の記載のない名所の手がかり)
            F.add("event", f"{r['name']}: {ev['name']}は{ev['text']}({ev.get('publisher') or ''})", place=r["name"], source=ev.get("publisher"),
                  url=ev.get("source_url"), source_class="official", extra={"_pref": r.get("prefecture"), "_city": r.get("city")})
        if r.get("care"):
            F.add("facility", f"{r['name']}: 行く前に: {r['care']}", place=r["name"])
        if r.get("closed_period"):                         # 段階82 第3部 1: 行けない時期(冬期閉鎖など)は安全・規制の事実として
            F.add("safety", f"{r['name']}: 行けない時期: {r['closed_period']}", place=r["name"], source=r.get("publisher"), url=r.get("url"),
                  source_class="official" if r.get("official") else None)
        if r["name"] in have:
            continue
        have.add(r["name"])
        km, label = GM.distance_text(r["name"], r.get("km"), cond.get("origin"), estimated=bool(r.get("km_estimated")),
                                     prefecture=r.get("prefecture"), city=r.get("city"), c=c)
        grp = _group_of(r.get("prefecture"), c) or (f"山の地点 {SP_base(r['mountain_site'])}" if r.get("mountain_site") else None)
        cands.append({"subject": _cand_subject(r.get("subject"), c), "rank": None, "name": r["name"], "chosen": False, "basis": "species", "group": grp,
                      **({"mountain_site": r["mountain_site"]} if r.get("mountain_site") else {}),   # 段階84 第1部 A: 山の地点に結びつく名所(都県の一覧の外でも範囲内)
                      "prefecture": r.get("prefecture"), "city": r.get("city"), "distance_km": km, "distance_text": label,
                      "theme": r["species"], "season": r.get("season"), "note": r.get("note"),
                      "reasons": [R["label"]] + ([r["note"]] if r.get("note") else [])})


def _place_key(name):
    from . import observations as O
    return O._key(re.sub(r"[(（].*$", "", name or ""))


def _species_rank_filter(question, cands, sprows, facts, c):
    """種を名指しした質問で、順位の付いた行(計画の順位)を、聞かれた種の名所だけにする。→ (候補, 外した名前, 聞かれた種の名所の鍵 か None)
    聞かれた種の名所 = 種の名所の一覧(sprows)にある場所と、現況・例年の目安の事実にその種が出てくる場所。min_places に満たなければ絞らない。
    種が無い質問・順位の無い経路では何もしない(鍵は None)。"""
    from . import guide_materials as GM
    R = c.get("species_rank_filter") or {}
    if not R or not sprows or not any(r.get("rank") is not None for r in cands):
        return cands, [], None
    key = _place_key
    words = GM.species_match_words(question)
    asked = {key(r["name"]) for r in sprows} | {key(n) for n in getattr(sprows, "dropped", ()) or ()}
    for f in facts:
        if f.get("place") and f["kind"] in ("current", "typical") and key(f["place"]) not in asked:
            body = re.sub(re.escape(f["place"]), "", f["content"])       # 場所の名前の中の語(梅の名前の公園など)では数えない
            if species_hit(words, body, c):
                asked.add(key(f["place"]))
    have = {key(r["name"]) for r in cands} & asked
    if len(have) < R["min_places"]["value"]:
        return cands, [], asked
    keep = [r for r in cands if r.get("rank") is None or key(r["name"]) in asked]
    dropped = [r["name"] for r in cands if r not in keep]
    n = 0
    for r in keep:
        if r.get("rank") is not None and dropped:
            n += 1
            r["rank"] = n
    return keep, dropped, asked


def _cand_subject(value, c):
    """第1部 1-2(2026-12-16): 名所の材料の対象・テーマの語 → 候補の対象(autumn_leaves・flowers・birds)。
    表(town_candidates.subject_of。wintering_birds・冬鳥は birds)にないものは None のまま(推測で埋めない)。"""
    return c["town_candidates"]["subject_of"].get(value) if value else None


def SP_base(name):
    from . import season_place as SP
    return SP._base_name(name)


def event_window(question, cond, now, c=None):
    """段階84 の続き A: 行事を探す期間。質問の月(「2月の」)→ その月(今月より前なら来年)、期間の語(来月・今週末)、
    指定の日付(既定の日でないとき)の順。なければ None。"""
    import calendar
    from . import facility_events as FE
    c = c or cfg()
    today = now.date() if hasattr(now, "date") else now
    qm = question_month(question, c)
    if qm:
        y = today.year + (1 if qm < today.month else 0)
        return date(y, qm, 1), date(y, qm, calendar.monthrange(y, qm)[1])
    win = FE.period_of(question, today)
    if win:
        return win
    if not cond.get("defaulted_date"):
        ds = [date.fromisoformat(str(d)[:10]) for per in cond.get("periods") or [] for d in per or [] if d]
        if ds:
            return min(ds), max(ds)
    return None


def _wd(d, c):
    return c["record_events"]["weekdays"][d.weekday()]


def _record_events(F, question, cond, now, env, c):
    """段階84 の続き A: 読んだ事実の記録の行事(event。年つきの日付・公式の発信・本文で確かめたもの)を、行事を聞いた質問と、
    種を挙げて期間を決めた質問(「2月の週末、梅を見たい」)の資料の事実にする。期間の内の行事、期間の内になければ期間のあとの行事を少し。
    行事の台帳(facility_events)・承認の要る施設の扱いは変えない(読んだ事実の記録だけ)。"""
    from . import guide_materials as GM
    from . import observations as O
    E = c["record_events"]
    today = now.date() if hasattr(now, "date") else now
    asked = any(w in (question or "") for w in E["event_words"])
    win = event_window(question, cond, now, c)
    spw = GM.species_match_words(question)
    if not (asked or (win and spw)):
        return
    if not spw and not asked:
        return
    rows = {}
    opol = O.load_policy()
    for sj in E["subjects"]:
        try:
            recs = O.read_records(sj, env, opol, include_themes=True)
        except (OSError, ValueError, KeyError):
            continue
        for r in recs:
            ev = r.get("event")
            if not isinstance(ev, dict) or not ev.get("start") or r.get("source_class") != "official" or not r.get("name"):
                continue
            try:
                st = date.fromisoformat(str(ev["start"])[:10])
                en = date.fromisoformat(str(ev.get("end") or ev["start"])[:10])
            except ValueError:
                continue
            if en < today:
                continue
            blob = " ".join(str(x or "") for x in (r.get("kind"), ev.get("name"), r.get("name")))
            if spw and not species_hit(spw, blob, c):
                continue
            key = (r["name"], ev.get("name"), st)
            if key not in rows or (ev.get("end") and not rows[key][3].get("end")):    # 同じ行事は 1 つ(終わりの日のある記録を先に)
                rows[key] = (st, en, r, ev)
    allr = sorted(rows.values(), key=lambda x: (x[0], x[2]["name"]))
    named = [x for x in allr if re.sub(r"[(（].*$", "", x[2]["name"]) in (question or "")]
    if named:                                             # 場所を挙げた質問(「桜山公園の冬桜の行事」)は、その場所の行事だけ
        allr = named
    inwin = [x for x in allr if not win or (x[1] >= win[0] and x[0] <= win[1])]
    pick = inwin[: E["max_in_window"]] or [x for x in allr if win and x[0] > win[1]][: E["max_after"]]
    for st, en, r, ev in pick:
        a = f"{st.year}年{st.month}月{st.day}日({_wd(st, c)})"
        b = f"{en.year}年{en.month}月{en.day}日({_wd(en, c)})"
        F.add("event", E["line"].format(name=r["name"], event=ev["name"], period=a if st == en else f"{a}〜{b}"),
              place=r["name"], source=r.get("publisher"), url=r.get("url"), source_class="official",
              extra={"_pref": r.get("prefecture"), "_city": r.get("city")})


def _species_leads(F, sprows, now, c):
    """日付の指定がない種の質問: コードの答えから写した全体の目安の文(「桜は、例年1月〜3月が目安です。」・「今は時期の外で…」)を、
    資料に入った名所の時期から作った文に置き換える(コードの答えの名所は資料の名所より少ないので、時期の幅が食い違う)。"""
    from . import guide_materials as GM
    from . import season_place as SP
    t = SP.cfg()["text"]
    today = now.date() if hasattr(now, "date") else now
    placed = {f["place"] for f in F.rows if f.get("place") and f["kind"] == "typical"}
    rows = [r for r in sprows if r["name"] in placed]            # 事実として資料に入った名所だけ(出典が使えない名所の時期を混ぜない)
    yr = set(c["research"].get("year_round_words") or [])
    if sprows and all(r.get("season") in yr for r in sprows):    # 段階82 第3部 1: 季節のない名所だけの種(苔)は、全体の目安の文を作らない
        return
    for sp, lines in GM.species_leads(rows or [dict(r, start=None, end=None) for r in sprows], today, c).items():
        lead_re = re.compile("^" + re.escape(sp) + "は、例年.+が目安です。$")
        old_lead = [f for f in F.rows if lead_re.match(f["content"])]
        old_when = [f for f in F.rows if SP.is_season_line(f["content"], t) or re.match("^" + re.escape(t["off_season"]).replace(r"\{month\}", r"\d+") + "$", f["content"])]
        for olds, new in ((old_lead, lines[0]), (old_when, lines[1] if len(lines) > 1 else "")):
            if new is None or (not new and not olds):
                continue
            if not new:                                  # 時期の分かる名所がない: 「今は時期の外で…」も書かない(行を外して番号を振り直す)
                F.rows[:] = [f for f in F.rows if f not in olds[:1]]
                for i, f in enumerate(F.rows):
                    f["id"] = f"F{i + 1:03d}"
                continue
            if olds:
                for f in olds[:1]:
                    f["content"], f["values"] = new, values(new, c)
            else:
                F.add("typical", new)


def _place_records(F, question, cands, cond, c, env=None):
    """段階78 第4部: 利用者が挙げた場所(「南伊豆」「松田町」)の、読んだ事実の記録のうち種と例年の時期のあるもの → 候補と事実。
    その場で調べて記録した名所が、作り直した資料に入るように。今年の現況は入れない(例年の時期・注意だけ)。"""
    from . import guide_materials as GM
    from . import observations as O
    from . import research as RS
    places = RS.question_places(question)
    if not places:
        return
    have = {r["name"] for r in cands}
    for sj in ("flowers", "birds"):
        try:
            rows = O.read_records(sj, env)
        except (OSError, ValueError, KeyError):
            continue
        for r in rows:
            if not r.get("name") or not (r.get("typical") or r.get("notice")) or (r.get("typical") and not r.get("kind")):
                continue                                  # 段階80 F: 「行く前に」だけの記録(種なし)も入れる
            city = r.get("city") or ""
            if not any(p in city or p in r["name"] for p in places):
                continue
            loc = f"{r.get('prefecture') or ''}{city}"
            if r.get("typical"):
                F.add("typical", f"{r['name']}({loc}): {r['kind']} {r['typical']}", place=r["name"], source=r.get("publisher"), url=r.get("url"),
                      source_class=r.get("source_class"), extra={"_pref": r.get("prefecture"), "_city": city})
            if r.get("notice"):
                F.add("facility", f"{r['name']}: 行く前に: {r['notice']}", place=r["name"], source=r.get("publisher"), url=r.get("url"),
                      source_class=r.get("source_class"))
            if r["name"] in have or not r.get("typical"):
                continue                                  # 「行く前に」だけの記録は候補にしない(事実だけ)
            have.add(r["name"])
            km, label = GM.distance_text(r["name"], None, cond.get("origin"), prefecture=r.get("prefecture"), city=city, c=c)
            cands.append({"subject": sj, "rank": None, "name": r["name"], "chosen": False, "basis": "species", "group": _group_of(r.get("prefecture"), c),
                          "prefecture": r.get("prefecture"), "city": city, "distance_km": km, "distance_text": label, "theme": r["kind"],
                          "reasons": [c["species_rows"]["label"]]})


def _line_facts(F, text, c, known_pubs, skip_blocks=False, skip_names=()):
    """コードの答え(4つの検査に通った文)の行のうち、腐りやすい値を含む行を事実にする。出典は行の中の発行元の名前から。
    skip_blocks: 計画の答えの候補の塊(①〜の行から空行まで)は、候補の事実(構造化)と重なるので入れない。
    見込み・選び方の文(line_skip_words)は事実ではないので入れない。"""
    from . import publisher as P
    body, urls = split_body(text, c["final"]["sources_heading"])
    by_name = dict(known_pubs)
    for u in urls:
        n = P.name(u)
        if n and n not in by_name:
            by_name[n] = u
    cls = {f["url"]: f["source_class"] for f in F.rows if f.get("url") and f.get("source_class")}
    hn = host_names()
    for u in urls:                                       # 台帳・施設・記録の名前(施設名・発行元)でも行と URL を結ぶ
        for n in sorted(hn.get(P.site_key(u)) or []):
            by_name.setdefault(n, u)
    in_block = False
    ctx = None
    for line in body:
        if not line.strip():
            in_block, ctx = False, None
        st = line.strip()
        mb = re.match(r"^[①-⑳]\s*(.+?)(?:\s+約\d+km)?$", st)       # 計画の答えの候補の行(「① 白鳥橋(長瀞) 約87km」)
        if mb:
            in_block, ctx = True, mb.group(1).strip()
            continue
        if in_block and skip_blocks and not line.lstrip().startswith("・"):
            in_block = False
        m = re.match(r"^\*\*(.+?)\*\*", st)                  # 名所の見出しの行(「**霧降高原 キスゲ平園地**(栃木県日光市) 約140km」)
        if m and not st.startswith("**" + m.group(1) + "**" + "の"):
            ctx = m.group(1)
        if st.startswith("#") or (m and st == f"**{m.group(1)}**"):
            continue
        s = re.sub(r"\*\*", "", st).lstrip("・-# ").strip()
        s = re.sub(r"^[①-⑳]\s*", "", s)
        if not s or s.startswith("http") or has_any(c.get("line_skip_words") or [], s):
            continue
        if skip_names and ((ctx and ctx in skip_names) or any(n in s for n in skip_names)):
            continue
        if not _perishable(s, c) and len(s) < c.get("min_plain_line_chars", 0):
            continue
        place = None
        if ctx and line.lstrip().startswith("・") and ctx not in s:
            s, place = f"{ctx}: {s}", ctx
        elif ctx and m:
            place = ctx
        hit = sorted((n for n in by_name if n and n in s), key=len, reverse=True)
        url = by_name[hit[0]] if hit else (URL_RE.findall(s) or [None])[0]
        if url is None and len(set(urls)) == 1:          # 出典が 1 つだけの答え
            url = urls[0]
            hit = [P.name(url)] if P.name(url) else []
        src = None
        pm = None if m else re.search(r"[(（]([^()（）\d]{2,30})[)）]\s*[。]?$", s)    # 行の終わりの括弧の発行元(名所の見出しの行の括弧は所在地)
        if pm and not has_any(c.get("not_publisher_words") or [], pm.group(1)) and re.search(c["publisher_name_re"], pm.group(1)):
            src = pm.group(1)
        if src is None:
            src = next((h for h in hit if h in known_pubs or re.search(c["publisher_name_re"], h)), None)
        if src is None and url:                          # URL のホストの台帳の名前(発行元らしいもの)
            src = next((h for h in sorted(hn.get(P.site_key(url)) or [], key=len) if re.search(c["publisher_name_re"], h)), None)
        kind = _line_kind(s, c) if _perishable(s, c) else "other"
        sc = cls.get(url) or (_source_class(url) if url else ("official" if _official_name(src, c) else None))
        F.add(kind, s, place=place, source=src, url=url, source_class=sc)


def _target_months(cond, now):
    ms = []
    for ds in cond.get("periods") or []:
        for x in ds:
            try:
                m = date.fromisoformat(x).month
            except (TypeError, ValueError):
                continue
            if m not in ms:
                ms.append(m)
    return ms or [now.month]


def _theme_words(question, subjects, c):
    """質問の語と対象 → テーマの語(カードを引く語)。
    段階80 E(提案1): 種の名前を含む別の語(芝桜・秋桜など。species_blob_exclude_re)は、質問の語として数えない(芝桜の質問で桜のテーマにしない)。"""
    from . import species_alias as SA
    out = []
    q = question or ""
    for a, b in SA.place_spans(q):                           # 地名の中の字(「桜木町」の桜)も数えない
        q = q[:a] + " " * (b - a) + q[b:]
    q = re.sub(c.get("species_blob_exclude_re") or r"(?!)", "", q)
    for t in c["card_themes"]:
        if t.get("subject") in (subjects or []) or any(w in q for w in t.get("question_words") or []):
            out += [w for w in t["words"] if w not in out]
    return out


def _is_closure(card):
    return isinstance(card.get("closure"), dict)


def _real_place(name):
    """名所・エリア・地域・出発地・山の辞書にある場所の名前か、場所の形の名前か(知識カードの場所の名前は数えない)。"""
    from . import areas as AR
    from . import guide_verify as GV
    from . import place_guard as PG
    if not name:
        return False
    if PG._norm(name) in PG.known_names() or AR.resolve(name) or name in GV._site_names():
        return True
    return bool(re.search(cfg()["place_suffix_re"], name))


def _real_or_asked(p, question):
    """場所の名前か(辞書にある・場所の形の名前・質問の場所らしい語)。"""
    from . import place_guard as PG
    try:
        asked = p in PG.candidates(question)
    except (KeyError, TypeError, ValueError):
        asked = False
    return _real_place(p) or asked


def _general_card(card, c):
    """一般の話(テーマ)のカードか: 場所の欄がテーマの語(冬桜・野鳥・紅葉・渡り鳥・カモなど)で、場所の名前でない。"""
    pl = card.get("place") or ""
    words = {w for t in c["card_themes"] for w in t["words"]} | set(c.get("general_place_words") or [])
    return any(w in pl for w in words) and not _real_place(pl)


def _plain_general_card(card, c):
    """段階80 A: 場所に結びつかない一般の話のカード(場所の欄が「桜一般」やテーマの語そのもので、ほかの場所の名前を添えていない)。"""
    pl = card.get("place") or ""
    words = {w for t in c["card_themes"] for w in t["words"]} | set(c.get("general_place_words") or [])
    plain = pl.endswith(c.get("species_card_place_suffix") or "一般") or pl in words
    return plain and _general_card(card, c) and (card.get("where") or pl) == pl


def _card_species(card):
    """一般の話のカードの種(場所の欄・題名の種の語。「桜一般」→ 桜、「冬桜」→ 冬桜)。分からなければ空。"""
    from . import season_place as SP
    for text in (card.get("place"), card.get("subject"), card.get("title")):
        got = [x["name"] for x in SP.resolve_all(text or "")]
        if got:
            return set(got)
    return set()


def _drop_unrelated_general(cards, question, cands, F, c, subjects=()):
    """段階81 第1部 3(本人の会話 2026-11-12): 場所を聞く質問(「秩父で見られる花は?」)では、
    その場所の候補にも質問にもない種の「一般の話」のカード(冬桜・バラの解説)を資料に入れない。種の分からない一般の話は残す。"""
    from . import season_place as SP
    blob = " ".join([question or ""] + [str(r.get("theme") or "") + " " + str(r.get("name") or "") for r in cands]
                    + [f["content"] for f in F.rows if f["kind"] == "typical"])
    have = {x["name"] for x in SP.resolve_all(blob)}
    kinds = set(SP._catalog_kinds()) | {w for sp in SP.cfg()["species"] for w in sp["words"]}
    rest = blob
    for k in sorted(kinds, key=len, reverse=True):          # 長い語から(「芝桜」の中の「桜」は数えない)
        if k in rest:
            have.add(k)
            rest = rest.replace(k, " ")
    have |= {x["name"] for k in list(have) for x in SP.resolve_all(k)}
    subject_words = [w for t in c["card_themes"] if t.get("subject") in (subjects or []) and t.get("subject") not in (c.get("species_drop_subjects") or [])
                     for w in t["words"]]                 # 紅葉・野鳥の質問は、候補が名所(種でない)なので、その対象の話(イチョウ・カエデ・カモ)は残す
    keep = []
    for k in cards:
        if k.get("link") == c["card_links"]["theme"]:
            sp = _card_species(k)
            blob = " ".join([k.get("title") or "", k.get("place") or "", k.get("subject") or ""])
            if sp and not sp & have and not any(w in blob for w in subject_words):
                continue
        keep.append(k)
    return [{**k, "id": f"K{i + 1:03d}"} for i, k in enumerate(keep)]


def _place_extra_ok(question, res, cands, towns, F, c, subjects=()):
    """段階81 第1部 3: 場所を聞く質問で、語りの材料を足すときに使ってよいカードか。
    一般の話は候補・質問の種のものだけ(_drop_unrelated_general と同じ判定)。場所の話は、質問の場所・市区町村・候補の名所に結びつくものだけ。"""
    from . import knowledge as K
    names = [n for n in list(_question_places(question, res)) + list(towns or []) + [r["name"] for r in cands]
             + [n for r in cands for n in r.get("merged_from") or []] if n and len(n) >= 2]

    def ok(r):
        if _general_card(r, c):
            k = {**r, "link": c["card_links"]["theme"]}
            return bool(_drop_unrelated_general([k], question, cands, F, c, subjects))
        return any(K.place_match(r, n) for n in names)
    return ok


def _broad_place(name):
    """都道府県・地域の呼び名(場所のカードを引くには広すぎる)。"""
    from . import sources as S
    if re.search(r"(都|道|府|県)$", name or ""):
        return True
    for r in S.load_regions()["regions"]:
        if name in [r["name"], *(r.get("aliases") or [])]:
            return True
    return False


def _place_cards(rows, places, c):
    """場所の名前に結びつくカード(分類の優先の順)。"""
    from . import knowledge as K
    pri = {k: i for i, k in enumerate(c.get("brief_category_order") or K.cfg()["category_priority"])}
    ps = [p for p in places if p and len(p) >= 2]
    hits = [r for r in rows if not _general_card(r, c) and any(K.place_match(r, p) for p in ps)]
    return sorted(hits, key=lambda r: (pri.get(r.get("category"), len(pri)), r.get("title") or ""))


def _cards(question, res, c, cand_names=(), months=(), event_texts=()):
    """知識カード(最大 max_cards 枚)。場所・種に結びつくカードを先に、続けてテーマと季節のカード。
    カードごとに結びつき(link): この場所の話 / この種の話 / 一般の話(テーマ)。冬季閉鎖のカードは事実の側に入れるので除く。"""
    from . import intent
    from . import knowledge as K
    L = c["card_links"]
    try:
        shown = [r for r in K.load_shown() if not _is_closure(r)]
    except (OSError, ValueError):
        shown = []
    out, seen = [], set()

    def push(rows, link, limit=None):
        n = 0
        for r in rows or []:
            t = r.get("title")
            if limit is not None and n >= limit:
                return
            if t and (t, r.get("place")) not in seen and len(out) < c["max_cards"]:
                seen.add((t, r.get("place")))
                out.append((r, link))
                n += 1
    event_q = (res.get("route") or (res.get("cond") or {}).get("route")) == "event" or (res.get("cond") or {}).get("intent") == "event"
    if event_q:                                           # 段階77 第1部 2: 行事の質問は、行事の場所・対象に直接結びつくカードだけ
        from . import guide_verify as GV
        names = sorted({n for n in GV._dictionary_places() for f in event_texts if n in f}, key=len, reverse=True)
        topics = _event_topics(event_texts, c)          # 段階77 の判断 3: 行事の対象(地質・野鳥など)まで絞る。地名の一致だけでは入れない
        push([r for r in _place_cards(shown, names, c) if _card_topic_hit(r, topics)],
             L["place"], c["place_cards_max"])
        return _card_rows(out, c)
    themew = {w for t in c["card_themes"] for w in t["words"]}
    places = [p for p in _question_places(question, res) if len(p) >= 2 and not _broad_place(p) and not any(w in p for w in themew)]
    pc = _place_cards(shown, places, c)[: c["place_cards_max"]]
    def is_place(r):
        return _real_place(r.get("place") or "") or any(K.place_match(r, p) and _real_or_asked(p, question) for p in places)
    push([r for r in pc if is_place(r)], L["place"])
    push([r for r in pc if not is_place(r)], L["species"])     # 場所の欄が種・現象の名前(冬桜など)
    words = [w for w in re.findall(c["species_word_re"], question or "") if w not in c["not_species_words"]]
    if words:                                             # 質問の種・現象の名前(ニッコウキスゲ・カワセミ・冬桜)
        sp = [r for r in shown if any(w in " ".join([r.get("title") or "", r.get("subject") or "", r.get("place") or ""]
                                                     + list(r.get("facts") or [])) for w in words)]
        sp.sort(key=lambda r: (not any(w in (r.get("subject") or "") + (r.get("title") or "") for w in words), r.get("title") or ""))
        push(sp, L["species"], c["species_cards_max"])
    route = res.get("route") or (res.get("cond") or {}).get("route")
    if route not in (c.get("species_card_skip_routes") or []):
        push(_species_cards(question, shown, c, route), L["species"], c["species_cards_max"])   # 段階79 第3部: 種のカード(「<種>一般」)
    try:                                                  # 質問の話題のカード(種の名前で引けたもの以外は一般の話として扱う)
        push([r for r in intent.cards_for(question) if _general_card(r, c) and not _excluded_topic(r, question, c)], L["theme"], c["species_cards_max"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    if cand_names:                                        # 答えに選んだ候補の場所のカード(上から)
        push(_place_cards(shown, list(cand_names)[: c["cand_card_places"]], c), L["place"], c["cand_cards_max"])
    plan_like = (res.get("route") or (res.get("cond") or {}).get("route")) == "plan"
    tw = _theme_words(question, (res.get("cond") or {}).get("subjects") or [] if plan_like and not places else [], c)   # 場所・知識の質問は質問の語のテーマだけ
    if tw and len(out) < c["max_cards"]:
        theme = []
        from . import guide_materials as GM
        from . import season_place as SP
        guard = bool(set(SP.group_members()) & set(GM.species_names(question)))   # 2026-12-16: カタカナの守りは仲間の語(カモ)を聞かれたときだけ(「ユリカモメ」の質問のテーマのカードは今までどおり)
        for r in shown:
            if not _general_card(r, c):
                continue                                  # 特定の場所のカードは一般の話にしない
            ms = (r.get("condition") or {}).get("months") or []
            if ms and months and not set(ms) & set(months):
                continue
            blob = " ".join([r.get("title") or "", r.get("subject") or "", r.get("place") or ""] + list(r.get("facts") or []))
            hit = sum(1 for w in tw if species_hit([w], blob, c, guard=guard))      # 段階80 E(提案1): 桜の語で芝桜のカードを引かない
            if hit:
                theme.append((-hit, r.get("title") or "", r))
        push([r for _h, _t, r in sorted(theme, key=lambda x: (x[0], x[1]))], L["theme"])
    return _card_rows(out, c)


def _species_cards(question, shown, c, route=None):
    """種の名前(梅・桜など)に当たるカードを、場所の欄が「<種>一般」のものを先に、聞かれた種ごとに順に 1 枚ずつ並べる
    (「梅と桜の見分け方」で桜のカードだけにならないように)。
    段階79 第4部の追記: 主題か場所の欄で種に当たるものを、題名だけで当たるもの(「ロウバイ(梅の仲間ではない)」)より先に。
    質問の経路に合う語りの種類(違いの質問なら「見分け方」。guide_mode.yaml の species_card_prefer)の文が多いものを先に。"""
    prefer = (c.get("species_card_prefer") or {}).get(route or "")
    from . import season_place as SP
    try:
        sps = SP.resolve_all(question)
    except (KeyError, TypeError, ValueError):
        return []
    groups = []
    for sp in sps:
        words = [w for w in list(sp.get("match") or []) + list(sp.get("includes") or []) + list(sp.get("words") or [])]
        g = [r for r in shown if species_hit(words, " ".join([r.get("title") or "", r.get("subject") or "", r.get("place") or ""]), c)]
        g.sort(key=lambda r: (not str(r.get("place") or "").endswith(c["species_card_place_suffix"]),
                              not species_hit(words, " ".join([r.get("subject") or "", r.get("place") or ""]), c),
                              -sum(1 for n in (r.get("narrative") or []) if prefer and n == prefer),
                              r.get("title") or ""))
        groups.append(g)
    out, seen = [], set()
    for i in range(max((len(g) for g in groups), default=0)):
        for g in groups:
            if i < len(g) and (g[i].get("title"), g[i].get("place")) not in seen:
                seen.add((g[i].get("title"), g[i].get("place")))
                out.append(g[i])
    return out


def _excluded_topic(card, question, c):
    """段階80 E(提案1): カードの題名・主題・場所の欄に、種の名前を含む別の語(芝桜・秋桜・梅雨など)があり、その語が質問にないか
    (桜の質問に芝桜のカードを一般の話として入れない)。"""
    ex = c.get("species_blob_exclude_re")
    if not ex:
        return False
    head = " ".join([card.get("title") or "", card.get("subject") or "", card.get("place") or ""])
    return any(m.group(0) not in (question or "") for m in re.finditer(ex, head))


def species_hit(words, blob, c=None, guard=True):
    """段階79 第3部: 種の名前が文にあるか。別の語の一部(「梅雨」の梅)は数えない(guide_mode.yaml の species_blob_exclude_re)。
    guard: 仲間の語(カモ)は前後がカタカナでないときだけ当てる(2026-12-16)。False なら今までどおり文字の並びで当てる。"""
    c = c or cfg()
    ws = [w for w in words if w]
    # 聞かれた種の名前そのものに当たる語(「芝桜」の質問の芝桜)は外さない(段階79 第4部の追記)
    b = re.sub(c.get("species_blob_exclude_re") or r"(?!)", lambda m: m.group(0) if any(m.group(0) in w for w in ws) else "", blob or "")
    from . import season_place as SP
    if not guard:
        return any(w in b for w in ws)
    return any(SP.word_in(w, b) for w in ws)                # 2026-12-16: 仲間の語(カモ)は前後がカタカナでないときだけ(「ユリカモメ」に当てない)


def _narrative(cards, question, cond, cands, sprows, months, c, extra_ok=None):
    """段階78 第3部 1: 語りの材料。少なければ、候補の場所・種・テーマに結びつくカードを足す(cards に追記。id は続きの番号)。"""
    from . import guide_materials as GM
    from . import guide_narrative as GN
    from . import knowledge as K
    N = c["narrative"]
    spw = GM.species_match_words(question)

    def pool():                                           # 種の質問は、その種の話のカードだけを材料にする(関係のない種の話で語らない)
        if not spw:
            return cards
        return [k for k in cards if species_hit(spw, " ".join([k.get("title") or "", k.get("place") or ""] + list(k.get("facts") or [])), c)]
    mat = GN.materials(pool(), N)
    if len(mat["items"]) >= N["min_items"] or cond.get("route") in N["skip_routes"] or cond.get("intent") == "event":
        return mat
    try:
        shown = K.load_shown()
    except (OSError, ValueError):
        return mat
    names = [r["name"] for r in cands if r.get("chosen")][:5] + [r["name"] for r in sprows][:5] + list(_question_places(question, {"cond": cond}))
    words = GM.species_match_words(question) + _theme_words(question, cond.get("subjects") or [], c)
    for r in GN.extra_cards(shown, cards, names, words, months, N, require_words=spw):
        if extra_ok and not extra_ok(r):                  # 段階81 第1部 3: 場所を聞く質問では、聞かれていない場所・種の話を足さない
            continue
        src = r.get("source") or {}
        facts = [seireki(x) for x in r.get("facts") or []]
        cards.append({"id": f"K{len(cards) + 1:03d}", "title": r.get("title"), "category": r.get("category"), "place": r.get("place"),
                      "link": c["card_links"]["theme"] if _general_card(r, c) else c["card_links"]["place"], "narrative": r.get("narrative"), "where": _where(r),
                      "facts": facts, "months": (r.get("condition") or {}).get("months"), "confidence": r.get("confidence"),
                      "source": src.get("name"), "url": src.get("url"), "checked_on": src.get("checked_on"),
                      "source_class": _source_class(src.get("url")), "values": values(" ".join(facts), c),
                     **({"contrasts": r["contrasts"]} if r.get("contrasts") else {})})   # 段階82 の続き: 2 つの種の見分け方(照合が読む)
    return GN.materials(pool(), N)


def _event_topics(event_texts, c):
    """行事の本文 → 行事の対象の語の組(地質・野鳥など。event_topics の語が行事の本文にあるもの)。"""
    blob = " ".join(event_texts or [])
    return [t for t in c["event_topics"] if any(w in blob for w in t["event_words"])]


def _card_topic_hit(card, topics):
    blob = " ".join([card.get("title") or "", card.get("subject") or "", card.get("category") or ""])     # 事実の文の語では選ばない(何の話かで選ぶ)
    return any(any(w in blob for w in t["card_words"]) for t in topics)


def _where(card):
    """段階79 第1部 4: カードの場所に、どこの話か(都県と市区町村)を付けた語。"""
    from . import guide_narrative as GN
    try:
        return GN.place_label(card)
    except (OSError, ValueError, KeyError, TypeError):
        return card.get("place")


def _card_rows(out, c):
    rows = []
    for i, (r, link) in enumerate(out, 1):
        src = r.get("source") or {}
        facts = [seireki(x) for x in r.get("facts") or []]
        rows.append({"id": f"K{i:03d}", "title": r.get("title"), "category": r.get("category"), "place": r.get("place"), "link": link,
                     "narrative": r.get("narrative"), "where": _where(r),
                     "facts": facts, "months": (r.get("condition") or {}).get("months"), "confidence": r.get("confidence"),
                     "source": src.get("name"), "url": src.get("url"), "checked_on": src.get("checked_on"),
                     "source_class": _source_class(src.get("url")), "values": values(" ".join(facts), c),
                     **({"contrasts": r["contrasts"]} if r.get("contrasts") else {})})   # 段階82 の続き: 2 つの種の見分け方(照合が読む)
    return rows


# ---- 例年の目安の候補(段階76 第1部) と 冬季閉鎖(第4部) ----

def _group_of(pref, c):
    for g in c["region_groups"]:
        if pref in g["prefectures"]:
            return g["name"]
    return None


def _covers(window, mds):
    if not isinstance(window, dict) or not window.get("start") or not window.get("end"):
        return False
    s, t = window["start"], window["end"]
    return any((s <= md <= t) if s <= t else (md >= s or md <= t) for md in mds)


def _origin_pref(origin):
    from . import origins
    try:
        o = origins.lookup(origin) or {}
    except (KeyError, TypeError, ValueError):
        o = {}
    return o.get("prefecture") or "神奈川県"


def typical_candidates(cond, now, scope, existing, c, pending):
    """今年の現況はないが、例年の時期が対象の日に当たる名所(ガイドのカタログから)。
    範囲が広い(wide): 地域の組ごとに最大 per_group 件。そのほか: 出発地の地域の組の外から 1 組 1 件で far_total 件まで。"""
    from . import guide
    from . import publisher as P
    themes = [t for sj in cond.get("subjects") or [] for t in c["typical_themes"].get(sj) or []]
    if not themes:
        return []
    mds = [x[5:10] for ds in cond.get("periods") or [] for x in ds] or [now.strftime("%m-%d")]
    origin = cond.get("origin")
    try:
        entries = guide.build()[0]
    except (OSError, ValueError, KeyError):
        return []
    # 2026-12-19(仮 O1): 種類を聞いた質問(「ニッコウキスゲ」)では、種類ごとの時期(season_by_kind)がある名所を、その種類の時期で当てる
    # (guide.find と同じ season_for_kinds。尾瀬は名所の時期が水芭蕉で、7 月のニッコウキスゲで候補に出なかった)。言葉はガイドの言い換えの表の長いものから
    gpol = guide.load_policy()
    q = cond.get("question") or ""
    word = next((w for w in sorted(gpol.get("words") or {}, key=len, reverse=True) if w and w in q), None)
    asked = ((guide.theme_of(word, gpol) or {}).get("kinds") or []) if word else []
    rows = []
    for e in entries:
        if not guide.approved(e) or e.get("scope") != "place" or e.get("theme") not in themes or not e.get("prefecture"):
            continue
        if e["name"] in existing:
            continue
        season = (guide.season_for_kinds(e, asked) if asked and e.get("season_by_kind") else e.get("season")) or {}
        if not _covers(season.get("window"), mds):
            continue
        rng = (e.get("range") or {})
        by = (rng.get("by_origin") or {}).get(origin)
        if by is None and origin and rng.get("from") != origin:     # 段階80 C(提案8): 出発地の距離がないときは、既定の出発地の距離を使わず出し直す
            from . import guide_materials as GM
            by = GM.straight_range(e["name"], origin, prefecture=e.get("prefecture"), city=e.get("municipality"))[0] or {"km": None}
        by = by or rng
        if by.get("status") == "out_of_range":
            continue
        src = [x for x in e.get("sources") or [] if x.get("url") and not P.unused_source(x["url"]) and x["url"] not in pending]
        if not src:
            continue
        if season.get("from_url") and (P.unused_source(season["from_url"]) or season["from_url"] in pending):
            continue                                      # 例年の時期の出どころが使わない情報源
        best = sorted(src, key=lambda x: (x.get("class") or "Z", x["url"]))[0]
        kinds = [k["kind"] for k in e.get("kinds") or [] if k.get("shown")]
        if asked and e.get("season_by_kind"):
            # 2026-12-19(仮 O1): 種類ごとの時期を持つ名所は、聞かれた種類だけを添える(水芭蕉の時期の文に、ニッコウキスゲを並べない)
            kinds = [k for k in kinds if any(q in k or k in q for q in asked)] or kinds
        rows.append({"name": e["name"], "prefecture": e["prefecture"], "municipality": e.get("municipality"),
                     "group": _group_of(e["prefecture"], c), "theme": e.get("theme"), "text": season.get("text"), "kinds": kinds,
                     "url": best["url"], "publisher": best.get("publisher"),
                     "source_class": "official" if best.get("class") in ("A", "B") else "secondary", "km": by.get("km")})
    rows.sort(key=lambda r: (r["group"] or "~", r["source_class"] != "official", r["km"] or 9999, r["name"]))
    own = _group_of(_origin_pref(origin), c)
    out, per = [], {}
    if scope == "wide":
        for r in rows:
            if r["group"] and per.get(r["group"], 0) < c["typical_candidates"]["per_group"]:
                per[r["group"]] = per.get(r["group"], 0) + 1
                out.append(r)
    else:
        far = sorted([r for r in rows if r["group"] and r["group"] != own],
                     key=lambda r: (r["source_class"] != "official", r["km"] or 9999, r["name"]))
        seen_g = set()
        for r in far:
            if r["group"] not in seen_g and len(out) < c["typical_candidates"]["far_total"]:
                seen_g.add(r["group"])
                out.append(r)
        themes_in = {r["theme"] for r in out}
        for r in sorted(far, key=lambda r: (r["theme"] in themes_in, r["source_class"] != "official", r["km"] or 9999, r["name"])):
            if r not in out and len(out) < c["typical_candidates"]["far_total"]:     # 段階77: 3 件まで埋める(別のテーマ(冬鳥の白鳥など)を先に)
                out.append(r)
    return out


def bird_highlights(question, cond, res, months, cands, c):
    """段階79 第2部: 範囲の指定がない野鳥の質問 → 季節の目玉がある観察地(最大 max 件。地域の組と目玉の種類が偏らないように)。
    → [{name, prefecture, city, group, theme, label, cards}]。範囲・場所・種の指定がある質問、野鳥以外の質問は []。"""
    from . import guide_materials as GM
    from . import knowledge as K
    H = c.get("bird_highlights") or {}
    if not H.get("sites") or (cond.get("subjects") or []) != ["birds"]:
        return []
    qp = [x for x in _question_places(question, res) if not _general_card({"place": x}, c)]     # 「渡り鳥は…」はテーマの語で場所ではない
    if cond.get("region") or cond.get("area_names") or GM.species_match_words(question) or qp:
        return []
    try:
        shown = [r for r in K.load_shown() if not r.get("retired")]
    except (OSError, ValueError):
        return []
    pri = {k: i for i, k in enumerate(c.get("brief_category_order") or K.cfg()["category_priority"])}
    months = sorted({(m - 1 + d) % 12 + 1 for m in months for d in range(H.get("months_ahead", 0) + 1)})   # この季節(対象の月と、そのすぐあと)
    rows = []
    for s in H["sites"]:
        cs = [r for r in shown if r.get("place") == s["card_place"] and not isinstance(r.get("closure"), dict)]
        ms = {m for r in cs for m in (r.get("condition") or {}).get("months") or []}
        if not cs or not ms & set(months):
            continue                                       # その場所のカードの月が対象の月に当たらない(季節の外)
        cs = [r for r in cs if not (r.get("condition") or {}).get("months") or set(r["condition"]["months"]) & set(months)]
        cs.sort(key=lambda r: (pri.get(r.get("category"), len(pri)), r.get("title") or ""))
        rows.append({**s, "group": _group_of(s["prefecture"], c), "cards": cs[: H.get("cards_per_site", 2)]})
    have = {r["name"] for r in cands if r.get("chosen")}
    rows = [r for r in rows if r["name"] not in have]
    groups = []
    for r in rows:
        if r["group"] not in groups:
            groups.append(r["group"])
    out, seen_t = [], set()
    while len(out) < min(H["max"], len(rows)):
        took = False
        for g in groups:
            pool = [r for r in rows if r["group"] == g and r not in out]
            if not pool or len(out) >= H["max"]:
                continue
            pick = next((r for r in pool if r["theme"] not in seen_t), pool[0])
            out.append(pick)
            seen_t.add(pick["theme"])
            took = True
        if not took:
            break
    return out if len(out) >= H.get("min", 1) else []


def _add_highlight_cards(cards, hl, c):
    """観察地の目玉のカードを資料のカードに足す(すでにあるカードは足さない)。"""
    seen = {k.get("title") for k in cards}
    add = []
    for h in hl:
        for r in h["cards"]:
            if r.get("title") not in seen:
                seen.add(r.get("title"))
                add.append((r, c["card_links"]["place"]))
    if not add:
        return cards
    rows = _card_rows(add, c)
    for i, k in enumerate(rows, len(cards) + 1):
        k["id"] = f"K{i:03d}"
    return cards + rows


def _highlight_materials(mat, cards, hl, c):
    """語りの材料に、観察地ごとの目玉の文を 1 点ずつ足す(種類「観察地の目玉」。カードの文のうち、その他でない文を先に)。"""
    from . import guide_narrative as GN
    N = c["narrative"]
    by_title = {k.get("title"): k for k in cards}
    items = list(mat.get("items") or [])
    have = {(i.get("card"), i.get("text")) for i in items}
    for h in hl:
        birds = [w for w in re.split(r"[・()（）とな冬のど\s]+", h.get("label") or "") if len(w) >= 2]
        best = None
        for title in [k.get("title") for k in h["cards"]]:
            k = by_title.get(title)
            if not k:
                continue
            for text, kind in zip(k.get("facts") or [], GN.kinds_of(k, N)):
                if re.search(N["not_material_re"], text) or (k.get("id"), text) in have:
                    continue
                score = (-sum(1 for w in birds if w in text), kind == N["other"])      # 目玉の鳥の名前がある文を先に、続けて語りの種類のある文
                if best is None or score < best[0]:
                    best = (score, k, text)
        if best:
            items.append({"kind": c["bird_highlights"]["material_kind"], "card": best[1].get("id"), "title": best[1].get("title"),
                          "place": f"{h['name']}・{h['prefecture']}{h['city']}", "text": best[2]})
    return {**mat, "items": items}


def _alt_filter(typ, question, cond, cands, clos, c):
    """段階78 第1部 4: 例年の目安の候補(遠くの代わりの行き先)を添えるか。
    種を聞く質問: 聞かれた種の候補だけ(ほかの種の行き先は付けない)。場所を聞く質問: その場所が今は楽しめない
    (対象の日が冬季閉鎖の時期に当たる・その場所の候補がない)ときだけ。そのほか(「今週末の紅葉」「今見られる花」)は今までどおり。"""
    from . import guide_materials as GM
    if cond.get("route") == "unknown_place":           # 段階80 A(提案4): 辞書にない地名は、別の場所の候補に置き換えない(調べる対象にする)
        return []
    words = GM.species_match_words(question)
    if words:
        return [t for t in typ if any(w in " ".join([t.get("theme") or "", *(t.get("kinds") or []), t.get("name") or ""]) for w in words)]
    if cond.get("route") in (c.get("alt_place_routes") or []) or cond.get("area_names"):
        closed = any(hit for _card, hit in clos)
        has_now = any(r.get("current_state") or r.get("basis") == "current" for r in cands)
        return typ if (not has_now and (closed or not cands)) else []
    return typ


def closures_for(names, months, c):
    """候補・質問の場所に結びつく冬季閉鎖のカード → [(カード, 対象の月に当たるか)]。"""
    from . import knowledge as K
    try:
        rows = [r for r in K.load() if _is_closure(r) and not r.get("retired")]
    except (OSError, ValueError):
        return []
    out = []
    for r in rows:
        keys = [r.get("place")] + list(r.get("place_aliases") or []) + list(r["closure"].get("areas") or [])
        keys = [k for k in keys if k and len(k) >= 2]
        if any(k in n or n in k for k in keys for n in names if n and len(n) >= 2):
            ms = r["closure"].get("typical_months") or []
            out.append((r, bool(set(ms) & set(months))))
    return out


def AR_scope(question, cond):
    from . import answer_plan as AP
    try:
        return AP.scope_of(question, cond.get("origin_source"), cond.get("refine"))
    except (KeyError, TypeError, ValueError):
        return None


def _question_places(question, res):
    from . import highlights as HL
    from . import place_guard as PG
    out = list((res.get("cond") or {}).get("area_names") or [])
    try:                                                  # 見どころの場所(質問に名前があるものだけ。「野鳥」の語から箱根にすり替えない)
        out += [p["name"] for p in HL.places(question) if p["name"] in (question or "") or
                (p.get("label") in (question or "") and _real_place(p.get("label")))]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        out += PG.candidates(question)
    except (KeyError, TypeError, ValueError):
        pass
    return [x for i, x in enumerate(out) if x and x not in out[:i]]


def _today_lines(d):
    """指示書 open-question-breadth 第4部 7: 対象の日に今日が入るとき、今日だと分かる書き方の 1 行(資料の Markdown)。"""
    T = cfg().get("today_line") or {}
    today = d.get("today")
    if not T.get("enabled") or not today or not any(today in (p or []) for p in d.get("periods") or []):
        return []
    t = date.fromisoformat(today)
    return [T["line"].format(md=f"{t.month}/{t.day}", wd=T["weekdays"][t.weekday()])]


def _dates_block(cond, now):
    from . import sources as S
    wk1 = S.next_weekend(now)
    wk2 = [wk1[-1] + timedelta(days=6), wk1[-1] + timedelta(days=7)]
    return {"today": now.date().isoformat(), "this_weekend": [d.isoformat() for d in wk1], "next_weekend": [d.isoformat() for d in wk2],
            "periods": cond.get("periods"), "defaulted_date": cond.get("defaulted_date"),
            **({"weekend_over": True} if cond.get("weekend_over") else {})}   # 返事 6: 今週末が終わって次の週末で答える(あるときだけ)


def weekend_over_line(d):
    """指示書 conversation-fixes-20261129 の返事 6: 今週末が終わって次の週末で答えるときの、答えの最初の文(なければ None)。
    日付は最初の期間(「次の週末(12/5・12/6)」)。"""
    W = cfg().get("weekend_over") or {}
    ps = [p for p in (d or {}).get("periods") or [] if p]
    if not W.get("enabled") or not (d or {}).get("weekend_over") or not ps:
        return None
    ds = [date.fromisoformat(x) for x in ps[0]]
    return W["line"].format(dates=W["date_sep"].join(f"{x.month}/{x.day}" for x in ds))


def _plan_parts(plan, subject=None):
    """計画の中の (対象, 順位の並び, 選んだ候補, 今年の情報がない候補) を、節・期間・対象ごとに集める。"""
    out = []
    sj = plan.get("subject") if plan.get("subject") not in (None, "all", "areas", "periods") else subject
    if sj is None:                                       # 2026-12-15(本人の決定 12番): 期間が 2 つの計画(「カモを見に行きたい」= 今週末と来週末)の
        inner = {(seg.get("plan") or {}).get("subject") for seg in plan.get("segments") or [] if isinstance(seg.get("plan"), dict)}   # まとめの順位の行は
        inner -= {None, "all", "areas", "periods"}       # 対象を持たない。節(期間ごと)の対象が 1 つにそろっていれば、その対象にする(候補の行の対象が空にならないように)
        if len(inner) == 1:
            sj = inner.pop()
    if plan.get("ranking") or plan.get("picks"):
        out.append((sj, plan.get("ranking") or [], plan.get("picks") or [], plan.get("no_this_year") or []))
    for seg in plan.get("segments") or []:
        if isinstance(seg.get("plan"), dict):
            out += _plan_parts(seg["plan"], seg.get("subject") or sj)
    for k, sub in (plan.get("subjects") or {}).items():
        if isinstance(sub, dict):
            out += _plan_parts(sub, k)
    return out


def _plan_row(r, picks, sj, pick=False):
    """計画の順位の 1 行 → 資料の候補の行(_candidates と、山の名前から入れる候補 _mountain_named_ranked で同じ形)。
    pick: 対象ごとに選んだ候補(_candidates が渡す。dict = この対象で選んだ・None = この対象では選んでいない)。
    False(既定)は今までどおり名前だけで選んだかを決める。"""
    px = (picks.get(r["name"]) or {}) if pick is False else (pick or {})
    return {"subject": r.get("subject") or px.get("subject") or sj, "rank": r.get("rank"), "name": r["name"],
            "chosen": r["name"] in picks if pick is False else pick is not None, "aim": r.get("aim"),
            "distance_km": r.get("distance_km"), "distance_estimated": bool(r.get("distance_estimated")),
            "score": r.get("score"), "breakdown": r.get("breakdown"),
            "outlook": r.get("outlook_label"), "phrase": px.get("phrase"), "current_state": r.get("current_state"),
            "current_date": r.get("current_date"), "prefecture": px.get("prefecture"),
            "not_chosen_reason": r.get("reason_label"), "reasons": list(px.get("reason_labels") or []),
            PLACE_SRC_KEY: r.get("id") or px.get("id")}     # 計画の行の id(コンシェル向けの項目の元。資料に出す前に外す)


def _candidates(workdir, c):
    """候補と順位(対象ごとに上位 max_candidates 件と、答えに選んだ候補すべて)。→ (行, 選んだ候補 {名前: pick}, 補足)"""
    from . import skeleton as SK
    p = Path(workdir) / "answer_plan.json"
    if not p.exists():
        return [], {}, None
    plan = json.loads(p.read_text(encoding="utf-8"))
    parts = _plan_parts(plan)
    picks = {x["name"]: x for x in SK._flat_picks(plan)}
    for _sj, _rk, pk, _ny in parts:
        for x in pk:
            if isinstance(x, dict) and x.get("name"):
                picks.setdefault(x["name"], x)
    # 2026-12-18(長時間の作業 L1): 選んだかは対象ごとに見る。同じ名前の名所が紅葉と花の両方にあるとき(旧古河庭園など)、
    # 花で選んだのに紅葉の行(過ぎている見込み)に「選んだ」が付き、花の行が名前の重なりで落ちていた
    by_sj = {}                                           # (対象, 名前) → 選んだ候補。対象の分からない選び(None)はどの対象にも当てる
    for x in SK._flat_picks(plan):
        if isinstance(x, dict) and x.get("name"):
            by_sj.setdefault((x.get("subject"), x["name"]), x)
    for sj, _rk, pk, _ny in parts:
        for x in pk:
            if isinstance(x, dict) and x.get("name"):
                by_sj.setdefault((x.get("subject") or sj, x["name"]), x)
    pick_of = lambda name, sj: by_sj.get((sj, name)) or by_sj.get((None, name)) or (None if sj is not None else picks.get(name))  # noqa: E731
    rows, seen = [], {}
    for sj, rk, pk, _ny in parts:
        top = [r for r in rk if isinstance(r, dict) and r.get("name") and r.get("reason") != "event_only"]     # 2026-12-25: 行事の案内だけの場所は候補に入れない(行事の事実は残る)
        keep = top[: c["max_candidates"]] + [r for r in top[c["max_candidates"]:] if pick_of(r["name"], r.get("subject") or sj)]
        if not top:
            keep = [{"rank": i + 1, **x} for i, x in enumerate(x for x in pk if isinstance(x, dict) and x.get("name"))]
        for r in keep:
            pk_ = pick_of(r["name"], r.get("subject") or sj)
            if r["name"] in seen:                        # 同じ名前は 1 行。先の行が選んでいない対象で、この行が選んだ対象なら、この行に置き換える(位置はそのまま)
                i = seen[r["name"]]
                if pk_ is not None and not rows[i]["chosen"]:
                    rows[i] = _plan_row(r, picks, sj, pk_)
                continue
            seen[r["name"]] = len(rows)
            rows.append(_plan_row(r, picks, sj, pk_))
    no_year = []
    for _sj, _rk, _pk, ny in parts:
        no_year += [x.get("name") for x in ny if isinstance(x, dict) and x.get("name") and x.get("name") not in no_year]
    return rows, picks, {"no_this_year": no_year, "origin_line": plan.get("origin_line")}


def _flower_place_kinds():
    """名所の名前(照合用の形)→ 花の種類(名所カタログ・名所の一覧)。"""
    from . import observations as O
    out = {}
    for x in O.all_candidates("flowers"):
        out.setdefault(O._key(x["name"]), set()).update(x.get("flower_kinds") or [])
    return out


def _add_closed_rules(F, cands, cond, now, c, question=None):
    """2026-12-26: 対象の日が全部、休園日の決まり(page_tiers.closed_rule)で休みの候補に、休園日の事実を足す(答えの「## 注意」に印つきで書けるように)。"""
    from . import page_tiers as PT
    P = PT.policy(c)
    doc = {"dates": _dates_block(cond, now), "now": now.isoformat()}
    day, last, seen = PT.first_day(doc), PT.last_day(doc), set()
    for x in PT.suspended_named(question, day, P):               # 2026-12-27: 名前を挙げて聞かれた場所が「当面の間休止」なら、候補に無くても休みの事実を書く
        if not any(x["text"] in (f.get("content") or "") for f in PT.place_facts(x["name"], F.rows)):
            F.add("safety", f"{x['name']}: {x['text']}", place=x["name"], source=x["publisher"], url=x.get("url"), source_class="official")
    for r in cands:
        hit = None if r.get("name") in seen else PT.closed_days(r, F.rows, day, last, P)
        if hit:
            seen.add(r["name"])
            if hit["fact"] is None:
                cl = PT.closed_rule(r, P)
                F.add("safety", f"{r['name']}: " + ("" if "当面の間" in cl["text"] else "休園日は") + (hit.get("rule") or cl["text"]), place=r["name"], source=cl["publisher"], url=cl.get("url"), source_class="official")
        elif r.get("name") not in seen:
            _add_dated_hours(F, r, day, last)


def _add_dated_hours(F, r, day, last):
    """2026-12-26(指示書 newyear 第1部): 年つきの期間の決まり(園の施設だけの休み・開館時間の短縮)に対象の日が入る候補に、その事実を足す。
    計画の行から来た候補には _candidate_facts がもう書いているので、手元の現況から足した候補(北本自然観察公園など)で抜けないように。場所は消さない。"""
    from . import closures as C
    from . import page_tiers as PT
    s = PT._spots().get(str(r.get("place_id") or "").split(":", 1)[-1]) or {}
    for k in ("hours", "closed"):
        v = s.get(k) if isinstance(s.get(k), dict) else {}
        dated = [x for x in C.parse(v.get("text") or "")["rules"] if x["kind"] == "range" and x.get("year")]
        if not dated or not any(C._in_range(day + timedelta(days=i), x) for x in dated for i in range((last - day).days + 1)) \
                or any(v["text"] in (f.get("content") or "") for f in PT.place_facts(r.get("name"), F.rows)):
            continue
        F.add("facility", f"{r['name']}: {v['text']}", place=r["name"], source=v.get("publisher") or s.get("name"), url=v.get("url"), source_class="official")


def _drop_older_current(rows, cs_block, keep_ids=()):
    """2026-12-26(本人の決定。決めてほしいこと 15): 同じ場所・同じ対象に新しい公式の記録があれば、古い「今年の現況」の事実を資料から外す。
    場所の中の区画(part)・花の種類・鳥の種類の違う記録と、どの花の記録か分からない古い記録(花の種類が 2 つ以上ある場所)は残す。
    聞かれた名所の節(出どころごとに並べる)がある資料では何もしない。記録のファイルは変えない。→ 外した id の一覧。"""
    from . import observations as O
    from . import page_tiers as PT
    if (cs_block or {}).get("places"):
        return []
    no = PT.policy()["newest"]["not_evidence_re"]
    groups = {}
    for f in rows:
        fl = f.get("fields") or {}
        if f.get("kind") == "current" and f.get("subject") and f.get("observed") and f.get("place") and f.get("source_class") != "user":
            groups.setdefault((O._key(f["place"]), f["subject"], fl.get("part") or None), []).append(f)
    drop, place_kinds = set(), None
    for (place, subject, _part), fs in groups.items():
        for old in fs:
            for new in fs:
                raw = str((new.get("fields") or {}).get("state") or "").strip()
                if str(new["observed"])[:10] <= str(old["observed"])[:10] or new.get("source_class") != "official" or not raw or re.search(no, raw):
                    continue
                if subject == "flowers":
                    a, b = PT.kinds_of(old), PT.kinds_of(new)
                    if place_kinds is None:
                        place_kinds = _flower_place_kinds()
                    one = len(place_kinds.get(place) or ()) == 1
                    if not (one or (a and a <= b) or (not a and not b)):
                        continue
                elif subject == "birds" and (old.get("record_kind") or None) != (new.get("record_kind") or None):
                    continue
                drop.add(old["id"])
                break
    drop -= set(keep_ids)
    if drop:
        rows[:] = [f for f in rows if f["id"] not in drop]
        op = (cs_block or {}).get("open") or {}
        for k in ("known", "earlier"):
            if op.get(k):
                op[k] = [x for x in op[k] if x.get("fact") not in drop]
    return sorted(drop)


def places_with_current(facts):
    """今年の現況(日付のある公式の記録。「少し前の様子」を除く)の事実がある場所の名前(照合用の形)。「足りないもの」を食い違わせないために使う。"""
    from . import observations as O
    return {O._key(re.sub(r"[(（].*$", "", f["place"])) for f in facts
            if f.get("kind") == "current" and f.get("place") and f.get("observed") and f.get("source_class") == "official"
            and not (f.get("fields") or {}).get("earlier")}


def _drop_no_current_notes(rows, c):
    """今年の現況の事実がある場所の、ほかの行に付いた「今年の現況は分かりません」の類いの言葉(guide_mode.yaml の no_current_notes)を外す。"""
    have = places_with_current(rows)
    for f in rows:
        if f.get("kind") == "current" or not f.get("place") or not _has_current(f["place"], have):
            continue
        for note in c.get("no_current_notes") or []:
            f["content"] = f["content"].replace(note, "")


def _has_current(name, have):
    from . import observations as O
    return O._key(re.sub(r"[(（].*$", "", name or "")) in have


def _missing(question, res, cands, facts, cards, extra):
    from . import place_guard as PG
    out = []
    have = places_with_current(facts)                    # 「今年の現況」に事実がある場所を、「現況がない」に入れない(本人の決定 2026-11-28)
    if extra and extra.get("no_this_year"):
        extra = {**extra, "no_this_year": [n for n in extra["no_this_year"] if not _has_current(n, have)]}
    for t in res.get("research_targets") or []:
        out.append(f"記録が足りない: {t.get('what')}" + (f"({t.get('where')})" if t.get("where") else ""))
    sp = res.get("season_place") or {}
    for m in sp.get("missing") or []:
        out.append(f"名所と例年の時期の記録がない種: {m}")
    for r in cands:
        if r["chosen"] and not r.get("current_state") and not _has_current(r["name"], have):
            out.append(f"今年の現況がない候補: {r['name']}")
    if extra and extra.get("no_this_year"):
        out.append("今年の情報が確認できていない候補: " + "、".join(extra["no_this_year"]))
    if cands and not any(r.get("current_state") or _has_current(r["name"], have) for r in cands):
        out.append("今年の現況の記録がある候補がない")
    try:
        qplaces = PG.candidates(question)
    except (KeyError, TypeError, ValueError):
        qplaces = []
    for p in qplaces:
        n = sum(1 for f in facts if p in f["content"])
        out.append(f"「{p}」についての確かめた事実は {n} 件")
    if (res.get("route") or (res.get("cond") or {}).get("route")) == "unknown_place":    # 段階80 A(提案4)
        line = cfg()["unknown_place_missing"]
        try:
            unk = PG.unknown_places(question)
        except (KeyError, TypeError, ValueError):
            unk = []
        out += [line.format(name=p) for p in unk]
    if not cards:
        out.append("この質問に結びつく知識カードがない")
    if not facts:
        out.append("確かめた事実がない(今年の状況・日付・行事は書けない)")
    if res.get("stage") in (3, 4):
        out.append("コードの答えも一部しか作れなかった(記録が少ない)")
    return out


def brief_id(question, now, prev=None, origin=None):
    key = [question, now.isoformat(), prev or ""] + ([origin] if origin else [])      # 引数の出発地(2026-12-01)は、あるときだけ(無ければ今までと同じ id)
    h = hashlib.sha1(json.dumps(key, ensure_ascii=False).encode("utf-8")).hexdigest()[:8]
    return f"b{now.strftime('%Y%m%d')}-{h}"


def brief_dir(env=None):
    return data_path(cfg()["brief_dir"], env)


def load(bid, env=None):
    return json.loads((brief_dir(env) / f"{bid}.json").read_text(encoding="utf-8"))


def build(question, *, now, env=None, prev=None, clock=None, obs_kw=None, origin=None, bird_refresh=None):
    """質問の文 → 資料(dict)。今の ask answer と同じ材料・同じ計画を、記録を残さずに(quiet)作る。
    origin: 引数の出発地(ask brief --origin。2026-12-01)。省くと今までどおり質問の文から決める。表に無い名前は ValueError。"""
    from . import answer_run as AR
    from . import origins
    c = cfg()
    origin = origins.argument_or_none(origin)            # 既定(東京。2026-12-14 から。以前は横浜)と同じ名前は、省いたのと同じ資料(id も。2026-12-01 返事 3 イ)
    bid = brief_id(question, now, prev, origin)
    from . import species_alias
    asked = question
    question, renamed = species_alias.normalize(question)   # 段階82 第1部: 資料・題・答えは認識した種の名前(カタカナ)で
    work = brief_dir(env) / f"{bid}.work"
    if work.exists():
        shutil.rmtree(work)                              # 同じ資料の作り直し(前回の作業の残りで結果を変えない)
    from . import answer_plan as AP
    tok = AP.GUIDE_RANK.set(True)                        # 続き 第2部: ガイドの資料の順位だけ、日付の無い現況を例年の目安と同じに数える
    try:
        res = AR.run(question, now=now, env=env, workdir=work, quiet=True, clock=clock, obs_kw=obs_kw, origin=origin,
                     bird_refresh=bird_refresh)           # 2026-12-15: 野鳥の集計の取り直し(build_refreshed から。読み直しを切ったときは渡さない)
    finally:
        AP.GUIDE_RANK.reset(tok)
    cond = res.get("cond") or {}
    pending = _pending_urls()
    F = _Facts(c, pending)
    cands, picks, extra = _candidates(work, c)
    m_rest = _mountain_named_ranked(question, cond, cands, picks, work, c)   # 2026-11-28: 山の名前を挙げた質問で、その山の名所(計画の順位にあるもの)
    named = _named_place_cands(question, cond, cands, picks, work, c, env)   # 2026-12-16: 名所の名前を挙げた質問
    fpath = work / "facts.json"
    known_pubs = _plan_facts(F, work, cands, picks, extra)
    if (cond.get("route") in (c.get("alt_place_routes") or [])) and cond.get("area_names") and not cands:
        cands += _area_plan(F, question, cond, now, env, work, c, clock, obs_kw, known_pubs)   # 段階78 第2部 1: エリア・山域の名所の計画
    from . import guide_materials as GM
    sprows = GM.species_rows(question, cond, env, c)           # 段階78 第2部 2・3: 種の名所の一覧
    _line_facts(F, res.get("text") or "", c, known_pubs, skip_blocks=bool(cands),
                skip_names={r["name"] for r in sprows} | {r["merged_from"] for r in sprows if r.get("merged_from")}
                | set(getattr(sprows, "dropped", ()) or ()))
    _species_facts(F, sprows, cands, cond, c)
    _dated_species_candidates(cands, res, cond, c)            # 段階85 第3部: 日付つきの種の質問で、その日に当たる種の名所を候補に
    if sprows and cond.get("defaulted_date") and (c["species_rows"].get("spread") or {}):
        _species_leads(F, sprows, now, c)                       # 段階78 の追記: 全体の目安を資料に入った名所の時期から
    _place_records(F, question, cands, cond, c, env)          # 段階78 第4部: 質問の場所の記録(その場で調べた名所を含む)
    _record_events(F, question, cond, now, env, c)            # 段階84 の続き A: 名所の記録の行事(年つき・公式)を、行事の質問と日付を決めた質問に
    if prev:
        try:
            pb = load(prev, env)
            for f in [x for x in pb.get("facts", []) if not (c.get("prev_one_level") and x.get("inherited"))][: c["max_prev_facts"]]:
                row = F.add(f["kind"], f["content"], place=f.get("place"), source=f.get("source"), url=f.get("url"),
                      source_class=f.get("source_class"), observed=f.get("observed"), read_at=f.get("read_at"), extra=f.get("fields"))
                if row:
                    row["inherited"] = True
        except (OSError, ValueError, KeyError):
            pb = None
    else:
        pb = None
    months = _target_months(cond, now)
    scope = (json.loads(fpath.read_text(encoding="utf-8")).get("scope") if fpath.exists() else None) or AR_scope(question, cond)
    typ = typical_candidates(cond, now, scope, {r["name"] for r in cands}, c, pending)
    names = [r["name"] for r in cands] + _question_places(question, res)
    clos = closures_for(names, months, c)
    typ = _alt_filter(typ, question, cond, cands, clos, c)       # 段階78 第1部 4: 関係のない代わりの行き先を付けない
    for t in typ:
        F.add("typical", f"{t['name']}({t['prefecture']}{t.get('municipality') or ''}): 例年 {t['text']}"
              + (f"({'・'.join(t['kinds'])})" if t["kinds"] else ""), place=t["name"], source=t.get("publisher"), url=t["url"],
              source_class=t["source_class"], extra={"_pref": t["prefecture"], "_city": t.get("municipality")})
        cands.append({"subject": _cand_subject(t.get("theme"), c), "rank": None, "name": t["name"], "chosen": False, "basis": "typical", "group": t["group"],
                      "prefecture": t["prefecture"], "city": t.get("municipality"), "distance_km": t.get("km"), "theme": t.get("theme"),
                      "reasons": [c["typical_candidates"]["label"]]})
    hl = bird_highlights(question, cond, res, months, cands, c)         # 段階79 第2部: 季節の目玉がある観察地
    for h in hl:
        cands.append({"subject": "birds", "rank": None, "name": h["name"], "chosen": False, "basis": "highlight", "group": h["group"],
                      "prefecture": h["prefecture"], "city": h["city"], "theme": h["label"], "highlight_cards": [k.get("title") for k in h["cards"]],
                      "reasons": [c["bird_highlights"]["label"]]})
    from . import chance as CH
    chances = CH.add(F, question, {**cond, "route": res.get("route") or cond.get("route")}, cands, now, env, c)   # 2026-12-23 本人の依頼: 条件つきの現象(氷の花)
    from . import event_picks as EP
    epicks = EP.add(F, question, {**cond, "route": res.get("route") or cond.get("route")}, now, c)   # 2026-12-23 本人の決定: 参加できるイベント
    from . import solo_watch as SW
    solo = SW.add(F, question, {**cond, "route": res.get("route") or cond.get("route")}, now, c)      # 2026-12-23 本人の決定: 自分でできる観察
    if m_rest:
        _mountain_named_town(F, question, cond, cands, m_rest, c)      # 2026-11-28: 計画の順位を作らない経路では、市区町村の名所の行の形で
    from . import guide_materials as GM
    q_areas = _question_areas(question, cond)              # 段階80 の追記3(本人の判断 2026-11-11): エリアの質問は、そのエリアの名所だけ
    area_label = "・".join(a["name"] for a in q_areas) or None
    if q_areas:
        towns = list(dict.fromkeys(ct for a in q_areas for ct in a["cities"]))
    else:
        towns = [] if (cond.get("area_names") or cond.get("region")) else GM.question_towns(question)
    if towns:                                             # 段階80 の追記(本人の判断 2026-11-11): 市区町村の名前の質問は、その市区町村の名所を候補にする
        cands, dropped = _town_candidates(F, cands, towns, cond, c, label=area_label, areas=q_areas)
        if extra and extra.get("no_this_year"):
            extra = {**extra, "no_this_year": [n for n in extra["no_this_year"] if n not in dropped]}
        if extra and dropped:
            extra = {**extra, "origin_line": None}
    cands, off_species, asked_places = _species_rank_filter(question, cands, sprows, F.rows, c)   # 2026-12-16: 種を名指しした質問は、その種の名所で順位の表を絞る
    ranked_names = {r["name"] for r in cands}
    if off_species:
        picks = {k: v for k, v in picks.items() if k not in off_species}
        if extra:
            extra = {**extra, "no_this_year": [n for n in extra.get("no_this_year") or [] if n not in off_species]}
            if not any(r.get("rank") is not None for r in cands):
                extra = {**extra, "origin_line": None}        # 順位の付いた行が残らなければ、選び方の行も出さない
    for r in cands:
        if not r.get("prefecture") or not r.get("city"):      # 段階80 E(提案11): 場所の欄が空の候補は、名所の辞書の都県・市町村で補う
            info = GM.place_info(r["name"])
            r["prefecture"] = r.get("prefecture") or info.get("prefecture")
            r["city"] = r.get("city") or info.get("city")
        r.setdefault("basis", "current" if r.get("current_state") and (r.get("current_date") or r.get("subject") == "birds"
                                            or not (_plan_policy().get("undated_current") or {}).get("as_typical")) else "typical")   # 続き 第2部: 日付の無い現況は「例年の目安」
        r["group"] = r.get("group") or _group_of(r.get("prefecture"), c)   # 日付つきの種の質問の候補は空で入っている(2026-12-16 夜)
        if "distance_text" not in r:                          # 段階78 第1部 2・3: 直線と明記。見積もりの距離は出さない。東京湾の向こう側は数字なし
            km, label = GM.distance_text(r["name"], r.get("distance_km"), cond.get("origin"), estimated=bool(r.get("distance_estimated")),
                                         prefecture=r.get("prefecture"), city=r.get("city"), c=c)
            r["distance_km"], r["distance_text"] = km, label
    pre_place = place_fields_before_merge(cands, c)           # コンシェル向けの項目(候補の ID・座標・山の地点)。まとめる前に名前ごとに
    cands, merges, merge_conflicts = merge_same_candidates(cands, F, c)    # 段階80 の追記5(本人の判断 2026-11-12): 名前の形が違う同じ場所を 1 つに
    attach_place_fields(cands, merges, pre_place, c)
    fill_places_by_name(cands, c)                             # 種の名所・例年の目安の候補: 名前・都道府県・対象がちょうど同じ名所の ID・座標
    names = [r["name"] for r in cands] + [n for r in cands for n in r.get("merged_from") or []] + _question_places(question, res)
    for card, hit in closures_for(names, months, c):
        cl = card["closure"]
        note = c["closure_note"]["in_period"] if hit else c["closure_note"]["out_period"]
        season_txt = (cl.get("season") or {}).get("text")
        F.add("safety", f"{card.get('place')}: {cl.get('name')}" + (f"({cl.get('section')})" if cl.get("section") else "")
              + f" 例年の冬季閉鎖 {cl.get('typical')}" + (f"。{season_txt}" if season_txt else "") + f"。{note}",
              place=card.get("place"), source=(card.get("source") or {}).get("name"), url=(card.get("source") or {}).get("url"),
              source_class="official", extra={"in_target": hit})
    cards = _cards(_card_question(question), res, c, cand_names=[n for r in cands if r.get("chosen") or r.get("basis") == "town" for n in [r["name"], *(r.get("merged_from") or [])]], months=months,
                   event_texts=[f["content"] for f in F.rows if f["kind"] == "event"])
    if pb:
        seen = {k["title"] for k in cards}
        for k in pb.get("cards") or []:
            if k["title"] not in seen and len(cards) < c["max_cards"]:
                cards.append({**k, "id": f"K{len(cards) + 1:03d}"})
    if hl:
        cards = _add_highlight_cards(cards, hl, c)
    if towns:                                             # 段階80 の追記: 市区町村の質問では、ほかの場所の話のカードを一般の話として使わない
        cards = [{**k, "id": f"K{i + 1:03d}"} for i, k in enumerate(k for k in cards if k.get("link") != c["card_links"]["theme"] or _plain_general_card(k, c))]
    extra_ok = None
    if towns or q_areas or cond.get("region") or cond.get("area_names"):   # 段階81 第1部 3: 場所を聞く質問では、候補にない種の一般の話を入れない
        cards = _drop_unrelated_general(cards, question, cands, F, c, cond.get("subjects") or [])
        extra_ok = _place_extra_ok(question, res, cands, towns, F, c, cond.get("subjects") or [])
    if (res.get("route") or cond.get("route")) == "unknown_place":   # 段階80 A(提案4): 辞書にない地名の質問では、ほかの場所の話のカードを使わない(一般の話だけ)
        cards = [{**k, "id": f"K{i + 1:03d}"} for i, k in enumerate(k for k in cards if _plain_general_card(k, c))]
    cards = _theme_card_filter(cards, question)              # 段階82 第3部 2: テーマ(苔など)の質問は、そのテーマの話のカードだけ
    if _asked_themes(question):
        prev_ok = extra_ok
        extra_ok = lambda r, _p=prev_ok: (_p is None or _p(r)) and bool(_theme_card_filter([r], question))   # 語りの材料で足すカードも同じ
    open_q = is_open_question(question, cond, towns, q_areas, c)
    if open_q and not _asked_themes(question):           # 段階83 第3部 3.3: 場所や種を決めない質問は、暦のカードが主な材料(先に入れる)
        cards += calendar_cards(question, cond, cands, months, c, open_q, start=len(cards), have_titles=[k.get("title") for k in cards])
    mat = _narrative(cards, question, cond, cands, sprows, months, c, extra_ok=extra_ok)     # 段階78 第3部 1: 語りの材料
    if not open_q and not _asked_themes(question):       # ほかの質問は、場所の話・種の話の材料を先に作ってから暦を 2 点まで足す
        cal = calendar_cards(question, cond, cands, months, c, open_q, start=len(cards), have_titles=[k.get("title") for k in cards])
        if cal:
            from . import guide_narrative as GN
            N = c["narrative"]
            cards += cal
            extra_items = []
            for k in cal:
                for text, kind in zip(k.get("facts") or [], GN.kinds_of(k, N)):
                    if kind in N["kinds"]:
                        extra_items.append({"kind": kind, "card": k["id"], "title": k["title"], "place": k.get("where"), "text": text})
                        break
            order = {kd: i for i, kd in enumerate(N["kinds"])}
            items = sorted(list(mat.get("items") or []) + extra_items, key=lambda x: order.get(x["kind"], len(order)))
            mat = {**mat, "items": items, "missing": [kd for kd in (mat.get("missing") or []) if not any(i["kind"] == kd for i in items)]}
    tale = tale_cards(question, cond, cands, sprows, c, start=len(cards))      # 段階83 第4部: 小話(1 点まで)
    if tale:
        cards += tale
        mat = {**mat, "items": list(mat.get("items") or []) + [{"kind": c["tale"]["kind"], "card": k["id"], "title": k["title"],
                                                               "place": k.get("where") or k.get("place"), "text": k["facts"][0]} for k in tale]}
    if hl:
        mat = _highlight_materials(mat, cards, hl, c)
    from . import research as RS
    targets = [] if cond.get("route") in c["species_rows"]["routes_skip"] else RS.needs(question, cond, sprows, _cands_for_needs(cands, F.rows, c), cards, F.rows, c)   # 段階78 第4部 1
    if towns and cond.get("route") not in c["species_rows"]["routes_skip"]:
        targets += _tentative_targets(question, towns, area_label, cands, targets, c)
    researched = RS.already_researched(question, now, env)   # 段階82 第3部 4: 同じ質問で調べるのは 1 回だけ
    if researched:
        targets = []
    no_trait = _species_without_cards(question, cards)   # 段階82 第2部 1: 聞かれた種の話のカードが 0 枚なら、公的な解説を調べる
    T = c["species_traits"]
    if not researched:
        targets += [{"what": sp, "where": None, "why": T["research_why"].format(sp=sp), "kind": "species_card"}
                    for sp in no_trait if not any(t.get("what") == sp and t.get("kind") == "species_card" for t in targets)]
        if (res.get("route") or cond.get("route")) == "species_dated" and not cands:      # 2026-12-25: 名所の記録が 1 つも無い鳥(ルリビタキなど)は、場所を調べてから答える
            targets += [{"what": x, "where": None, "why": T["no_place_why"].format(sp=x)} for x in _birds_without_places(question)]
    sobs = seasonal_rows(question, {**cond, "_towns": towns}, cands, now, env, c)     # 段階83 第2部: 例年この時期の観察記録
    _vc_facts(F, question, cands, now, env, c)              # 本人の判断(2026-11-15 の 1): 承認済みの施設の発信(新しいものを先に・古い現況を外す)
    mat, cards, sobs = _reserve_slots(mat, cards, sobs, question, cond, cands, months, now, env, c)   # 段階85 第4部 2: 観察記録と暦の枠
    _month_list_facts(F, question, cond, cands, now, env, c)   # 月別の花の一覧に名前が載るだけの記録(例年の時期にしない)
    _notice_facts(F, cands, now, env, c)                  # 今も有効な通行止め・閉鎖・復旧中の案内は、その場所を案内する答えに添える
    from . import current_status as CS
    cs_block = None
    if CS.on(c):                                          # 指示書 docs/current-status-instructions.md 第 2〜5 部: 聞かれた名所の今年の現況(場所ごと・出どころごと)
        cs_block = CS.build_block(CS.add_facts(F, question, cond, cands, now, env, c, named=named), question, cond, now, env, c)
        targets += CS.research_targets(cs_block, {**cond, "route": res.get("route") or cond.get("route")}, now, c)   # 第 4 部
        if not cs_block["places"] and CS.is_open(question, {**cond, "route": res.get("route") or cond.get("route")}, [], towns or q_areas, c):
            ob = CS.add_open_facts(F, question, cond, cands, now, env, c)   # 指示書 open-question-breadth 第 1 部: 開いた質問の手元の今年の現況と、広く探す対象
            open_hours = CS.open_once_hours(c)                # 返事の反映2 の 5: 開いた質問は毎回広く探す(調べた印は同じ答えの流れの中だけ数える)
            ob["searched"] = CS.searched_for(question, ob["where"], now, env, c, hours=open_hours)
            cs_block["open"] = ob
            off = (res.get("route") or cond.get("route")) == "season_place" and bool((res.get("season_place") or {}).get("off_season"))
            researched_open = RS.already_researched(question, now, env, hours=open_hours)
            targets += [] if researched_open or off else CS.open_targets(ob, question, now, env, c)   # 段階82 第3部 4: 同じ質問で調べるのは 1 回だけ。本人の返事 4: 時期の外の種の質問は広く探さない
            for r in cands:
                if "distance_text" not in r:                  # 足した候補にも、ほかの候補と同じ距離の語・地域の組
                    if not r.get("prefecture") or not r.get("city"):      # 2026-12-16: 都県・市区町村が空の記録(箱根の宮ノ下など)も、名所の辞書で補う
                        info = GM.place_info(r["name"])
                        r["prefecture"] = r.get("prefecture") or info.get("prefecture")
                        r["city"] = r.get("city") or info.get("city")
                    r["group"] = r.get("group") or _group_of(r.get("prefecture"), c)
                    km, label = GM.distance_text(r["name"], r.get("distance_km"), cond.get("origin"), prefecture=r.get("prefecture"), city=r.get("city"), c=c)
                    r["distance_km"], r["distance_text"] = km, label
        elif not cs_block["places"]:
            CS.add_candidate_facts(F, question, {**cond, "route": res.get("route") or cond.get("route")}, cands, now, env, c)   # 2026-12-03: 日付つきの種の質問でも、候補の名所の手元の今年の現況を事実に
        if any(t.get("kind") in ("open_breadth", "current_status") for t in targets):   # 指示書 open-question-breadth の続き 1-3: 見つけた公式ページの一覧から最初に読む
            from . import pending_sources as PS
            sp_names, sp_words = CS._open_species(question)
            targets = PS.attach(targets, cond, now, env, species_words=sp_words if sp_names else None,
                                wide=scope == "wide", current_names=[r["name"] for r in cands if r.get("basis") == "current"])   # 本人の返事 3
    refresh_pages = _refresh_targets(question, cond, cands, now, env, c, F.rows)   # 段階85 第1部: 資料に入る候補の、有効期間切れの現況のページ(2026-12-25: 開いた質問で足した場所も入るように、足したあとで選ぶ)
    add_missing_place_fields(cands, c)                    # あとから足した候補にも、ID・座標の欄を(2026-12-17)
    fill_missing_distances(cands, cond.get("origin"), c)  # 写した座標があるのに距離が無い候補の距離を出す(2026-12-18 L3)
    _same_distance(targets, cands)                        # 同じ場所の距離を、候補と「最初に読むページ」でそろえる(2026-12-25)
    lower_past_leaves(cands, cond, now, c)                # 時期を過ぎた紅葉を、外さずに並びのうしろへ(先の期間 2026-12-16 夜、近い期間 2026-12-17 夜)
    _one_distance(F.rows, cands)                          # 同じ場所の距離を、候補の表と事実の行で 1 つにそろえる(2026-12-16)
    _add_closed_rules(F, cands, cond, now, c, question)             # 対象の日が休園日の決まりで全部休みの場所の、休園日の事実(2026-12-26)
    _drop_no_current_notes(F.rows, c)                     # 「今年の現況」に事実がある場所の行に「今年の現況は分かりません」を残さない
    _mark_stale(F.rows, cond, now, c)
    _drop_older_current(F.rows, cs_block, re.findall(r"F\d{3,}", json.dumps([chances, epicks, solo], ensure_ascii=False, default=str)))   # 新しい公式の記録がある場所の、古い記録を外す(2026-12-26)
    from . import swan_pick as SWP
    swan = SWP.find(question, {**cond, "route": res.get("route") or cond.get("route")}, F.rows, cands, now, c)      # 2026-12-26: 近場の冬の白鳥(候補 1 件。強制しない)
    species_note = None
    if asked_places is not None and not off_species and any(r.get("rank") is not None for r in cands):
        n_asked = sum(1 for r in cands if r["name"] not in ranked_names or _place_key(r["name"]) in asked_places)     # あとから足した今年の現況の場所も数える
        if n_asked < c["species_rank_filter"]["min_places"]["value"]:
            species_note = c["species_rank_filter"]["few_note"].format(species="・".join(GM.species_names(question)), n=n_asked)
    doc = {
        "schema": "ikimonobiyori-guide-brief/1", "generator": generator_info(now), "id": bid, "question": question, "now": now.isoformat(),
        **({"asked": asked, "species_renamed": [list(x) for x in renamed]} if renamed else {}),
        "previous": {"id": prev, "question": (pb or {}).get("question")} if prev else None,
        "dates": _dates_block(cond, now), "intent": cond.get("intent"), "route": res.get("route") or cond.get("route"),
        "off_season": bool((res.get("season_place") or {}).get("off_season")) if (res.get("route") or cond.get("route")) == "season_place" else False,   # 本人の返事 2・4(2026-11-28)
        "scope": "region" if cond.get("region") else "areas" if cond.get("area_names") else (scope or "default"),
        "region": cond.get("region"), "areas": cond.get("area_names"), "subjects": cond.get("subjects"),
        "origin": cond.get("origin"), "origin_source": cond.get("origin_source"),
        "asked_mountain": asked_mountain(question, cands, F.rows, c),      # 2026-11-28: 聞かれた山の名所(山の名前から候補を足した資料だけ。ほかは null)
        **({"asked_place": ap} if (ap := asked_place(named, cands, F.rows, sobs, c)) else {}),     # 2026-12-16: 聞かれた場所(あるときだけ)
        "candidates": cands, "candidates_note": "\n".join(x for x in (species_note, (extra or {}).get("origin_line")) if x) or None,
        "candidate_merges": merges, "candidate_merge_conflicts": merge_conflicts,
        "facts": F.rows, "seasonal_obs": sobs, "cards": cards, "narrative": mat,
        "missing": _missing(question, res, cands, F.rows, cards, extra)
        + ([c["town_candidates"]["none_missing"].format(where=area_label or "・".join(towns))] if towns and not cands else [])
        + [c["species_traits"]["missing_line"].format(sp=sp) for sp in no_trait]
        + ([c["research"]["done_line"]] if researched and not any(t.get("kind") == "open_breadth" for t in targets) else [])
        + (CS.missing_lines(cs_block, c) if cs_block else [])
        + [f"調べる: {t['why']}" for t in targets],
        "research": {"targets": targets, "notice": _with_given(answer_notice(question, targets, now, env, c), question, now, env, c, bid)}, "refresh_pages": refresh_pages,
        **({"current_status": cs_block} if cs_block is not None else {}),
        **({"conditional_phenomena": chances} if chances else {}),
        **({"event_picks": epicks} if epicks else {}),
        **({"swan_pick": swan} if swan else {}),
        **({"solo_watch": solo} if solo else {}),
        **({"photos": fp} if (fp := form_photos(question, env)) else {}),
        "rules": _rules_for(c, cond),
        "fallback": {"text": res.get("text") or "", "stage": res.get("stage"), "status": res.get("status")},
    }
    from . import page_tiers as PT
    from . import year_end_open as YE
    ck = YE.of(F, cond, now, env, c)
    YE.mark_facts(F, cands, ck)
    _notice_facts(F, YE.no_gate_without_notice(F, cands, ck), now, env, c)      # 2026-12-26(本人の指示): 門のない場所は、通行止めなどのお知らせがあれば書く(あとから足した候補の分)
    PT.assign(doc, c)
    YE.add_block(doc, F, ck, c)                          # 2026-12-26: 年末年始の日は、場所ごとの開園の照らしを資料に書く
    from . import event_starts as ES
    ES.add_block(doc, F, c)                              # 2026-12-27: 対象の日より後に始まる行事(まつり)の始まる日
    PT.plain_reasons(cands, c)                           # 2026-12-26: 「今年の情報がない」が段(今年の裏づけあり)と食い違う行の文だけ直す
                                                         # 2026-12-19 指示書 page-unify 2-2・2-4: ページの段・閉まる場所・いちばん新しい今年の現況(ページ・レーダー・コンシェルが読む)
    unread = RS.unread_for(question, bid, now, env)      # 2026-12-07 夜 第7部 7-2: 読めなかった情報源の決まった文(照合で確かめる)
    if unread:
        doc["unread_sources"] = unread
    return doc


RULES_ORIGIN_SOURCES = ("argument", "question", "follow_up")


def _rules_for(c, cond):
    """資料の決まり。出発地が既定と違うとき、範囲・距離の決まりの「東京から」(既定。2026-12-14 から。以前は横浜)をその出発地にする。
    引数(origin_source: argument。2026-12-01)と、質問の文・追質問の出発地(question・follow_up。2026-12-01 返事 2 イ)。
    表に無い地名で既定に戻したとき(unknown)と既定(default)は今までどおり。"""
    rules = list(c["rules"])
    from . import origins
    o, dflt = cond.get("origin"), origins.default_name()
    if cond.get("origin_source") not in RULES_ORIGIN_SOURCES or not o or o == dflt:
        return rules
    return [r.replace(f"{dflt}から", f"{o}から") for r in rules]


def _pref_short(p):
    return re.sub(r"[都道府県]$", "", p or "")


def _reserve_slots(mat, cards, sobs, question, cond, cands, months, now, env, c):
    """段階85 第4部 2: 紅葉や野鳥の候補がある質問でも、語りの材料に「例年この時期の観察記録」を 1〜2 点、「季節の暦」を 1 点、先に取っておく。
    公式の現況がない候補には、その地域の観察記録の印を候補のそばに置く(「今年の状況は確かめられていません」のあとに傾向を続けて書けるように)。"""
    R = c.get("reserve") or {}
    route = cond.get("route")
    if not R or route in (c["narrative"].get("skip_routes") or []) or route in (R.get("skip_routes") or []):
        return mat, cards, sobs
    mat = dict(mat or {"items": [], "missing": []})
    items = list(mat.get("items") or [])
    if not sobs and R.get("fallback_question"):             # 紅葉だけの質問など: 分類を決めない質問の形で、地域の観察記録を引く
        try:
            sobs = seasonal_rows(R["fallback_question"], {k: v for k, v in cond.items() if k not in ("subjects", "route")}, cands, now, env, c)
        except (OSError, ValueError, KeyError, TypeError):
            sobs = []
    n_obs = R["seasonal_obs"]["value"] if isinstance(R.get("seasonal_obs"), dict) else (R.get("seasonal_obs") or 0)
    have = {i.get("card") for i in items}
    for r in (sobs or [])[:n_obs]:
        if r["id"] not in have:
            items.append({"kind": R["obs_kind"], "card": r["id"], "title": r.get("category"), "place": r.get("region"), "text": r["content"]})
    cal_link = c["calendar"]["link"]
    if not any(i.get("card") in {k["id"] for k in cards if k.get("link") == cal_link} for i in items):
        cal = [k for k in cards if k.get("link") == cal_link]
        if not cal:
            try:
                cal = calendar_cards(question, cond, cands, months, c, True, start=len(cards), have_titles=[k.get("title") for k in cards])[:1]
                if not cal and R.get("fallback_question"):     # 紅葉の質問で木の葉や実の暦がないときなど: 対象を決めない形で 1 枚
                    cal = calendar_cards(R["fallback_question"], {k: v for k, v in cond.items() if k not in ("subjects", "route")}, cands, months, c,
                                         True, start=len(cards), have_titles=[k.get("title") for k in cards])[:1]
            except (OSError, ValueError, KeyError, TypeError):
                cal = []
            cards = list(cards) + cal
        if cal and cal[0].get("facts"):
            items.append({"kind": R["calendar_kind"], "card": cal[0]["id"], "title": cal[0].get("title"), "place": cal[0].get("where"),
                          "text": cal[0]["facts"][0]})
    for r in cands:                                          # 公式の現況がない候補のそばに、その地域の観察記録の印
        if r.get("basis") == "current" or r.get("current_state"):
            continue
        pref = _pref_short(r.get("prefecture"))
        ids = [o["id"] for o in sobs or [] if pref and pref in (o.get("region") or "")]
        if ids:
            r["seasonal_obs_ids"] = ids[: n_obs]
    mat["items"] = items
    return mat, cards, sobs


def _dated_species_candidates(cands, res, cond, c):
    """段階85 第3部(取りこぼしの点検): 種 + 日付の質問(「2月の週末、梅を見たい」)は、種の名所の一覧を作らない経路(species_rows.routes_skip)なので、
    その日に当たる種の名所(今までの答えの経路が選んだ名所)が、事実はあっても候補に入らなかった。その名所を候補に入れる。"""
    if (res.get("route") or cond.get("route")) != "species_dated":
        return
    have = {r.get("name") for r in cands}
    sp = res.get("season_place") or {}
    for n in sp.get("spots") or []:
        if n and n not in have:
            have.add(n)
            cands.append({"subject": _cand_subject((sp.get("subjects") or {}).get(n), c), "rank": None, "name": n, "chosen": False, "basis": "species", "group": None,
                          "theme": "・".join(sp.get("species") or []) or None, "reasons": [c["species_rows"]["label"]]})


def _vc_facts(F, question, cands, now, env, c):
    """段階85 の続き(本人の判断 2026-11-15 の 1): 承認済み・季節内の施設の、いちばん新しい発信(visitor_centers.fact_rows。承認の条件の
    allowed_fields のとおり、種名を使わない施設は種名なし)を、施設の場所の語(plan.yaml の skeleton.visitor_center_places)が質問か候補の名前に
    あるとき、資料の今年の現況に入れる。同じ施設のサイトの、それより古い現況の事実は外す(古い日付と新しい日付が並ばないように)。"""
    from urllib.parse import urlsplit
    from . import answer_plan as AP
    from . import visitor_centers as VC
    try:
        rows = VC.fact_rows(now.date(), env=env)
        places = (AP.load_policy().get("skeleton") or {}).get("visitor_center_places") or {}
        centers = {x["id"]: x for x in VC.load_centers()}
    except (OSError, ValueError, KeyError):
        return
    words = (question or "") + " " + " ".join(str(r.get(k) or "") for r in cands for k in ("name", "city"))
    for r in rows:
        if not any(w in words for w in places.get(r["center"]) or []):
            continue
        host = (urlsplit((centers.get(r["center"]) or {}).get("site_url") or r["url"]).hostname or "").lower()
        new_md = _md(r["date"])
        same = lambda f: (urlsplit(f.get("url") or "").hostname or "").lower() == host or r["name"] in str(f.get("source") or "")   # noqa: E731

        def fact_day(f):                                  # 事実の観測の日(欄がなければ本文の「M/D時点」。年は記録の年とする)
            if f.get("observed"):
                return str(f["observed"])[:10]
            m = re.search(r"(\d{1,2})/(\d{1,2})時点", f.get("content") or "")
            return f"{r['date'][:4]}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else None
        old = [f for f in F.rows if f["kind"] == "current" and same(f) and fact_day(f) and fact_day(f) < r["date"]]
        for f in old:
            F.rows.remove(f)
        same_day = [f for f in F.rows if f["kind"] == "current" and same(f) and fact_day(f) == r["date"]]
        if same_day:                                      # 同じ日の発信がもう資料にある
            _link_vc_fact(same_day, r, places.get(r["center"]) or [], cands)
            continue
        place = next((w for w in places.get(r["center"]) or [] if w in words), None)
        F.add("current", r["line"], place=place, source=r["name"], url=r["url"], source_class="official", observed=r["date"])
        _ = new_md


def _link_vc_fact(rows, r, place_words, cands):
    """2026-11-30(指示書 biyori-stage4-followup 2-1。I7): 施設の発信が、今までの形の答えの行(「○○は、11/27時点で『…』と発信しています。」)から
    先に事実になっていると、その事実は place・observed が null のまま残る(_line_facts は行の文しか持たない)。同じ施設・同じ日・状態の語が
    文にある事実に、記録の年つきの日付(observed)と、施設の場所の語のうち候補の名前と同じもの(place)を入れる。値がある項目は変えない。
    文・id・候補の現況は変えない(段で分かれた状態を 1 つの語にまとめない)。"""
    names = {str(x.get("name") or "") for x in cands}
    place = next((w for w in place_words if w in names), None)
    for f in rows:
        if r.get("state") and r["state"] not in (f.get("content") or ""):
            continue
        if not f.get("observed"):
            f["observed"] = r["date"]
        if not f.get("place") and place:
            f["place"] = place


def _vc_targets(rows, order, now, env, seen=()):
    """段階85 の続き(本人の判断 2026-11-15 の 1): 資料に事実が入っている、台帳で承認済み・季節内の施設(ビジターセンター・自然観察施設)の
    情報ページ(台帳の info_url)のうち、施設の有効期間(page_cache.ttl_hours.visitor_center)を過ぎたもの。通信しない。"""
    from . import auto_refresh as AU
    from . import page_cache as PC
    from . import visitor_centers as VC
    try:
        centers = VC.load_centers()
        reports = VC.read_reports(env)
        reads = PC.last_reads(now, env)
    except (OSError, ValueError, KeyError):
        return []
    out = []
    for c in centers:
        if not VC.usable_center(c, now.date())[0] or not c.get("info_url"):
            continue
        urls = {r.get("url") for r in reports if r.get("center") == c["id"] and r.get("url")}
        hit = [f for f in rows if f.get("url") in urls or (f.get("source") and c["name"] in str(f.get("source")))]
        if not hit or AU.url_key(c["info_url"]) in seen:
            continue
        last = max([t for t in (reads.get(u) for u in urls | {c["info_url"]}) if t is not None], default=None)
        if last is not None and now - last < PC.ttl("visitor_center"):
            continue
        mine = [r for r in reports if r.get("center") == c["id"]]
        cur = max(mine, key=lambda r: str(r.get("date"))) if mine else {}
        place = next((f.get("place") for f in hit if f.get("place") in order), hit[0].get("place"))
        out.append({"name": place or c["name"], "subject": None, "url": c["info_url"], "publisher": c["name"], "kind": "visitor_center",
                    "center": c["id"], "source_class": c.get("class"), "reason": "expired", "current_date": cur.get("date"),
                    "last_read": last.isoformat() if last else None})
    return out


def _refresh_targets(question, cond, cands, now, env, c, F_rows=()):
    """段階85 第1部: 資料に入る候補の、承認済みの現況の情報源のうち有効期間が切れたページ(最大 max_pages)。通信しない。
    台帳の covers で候補に結ぶ・期限切れはページごと・経路や「避ける」側に関係なく全部の候補を見る(brief_refresh.py)。"""
    from . import auto_refresh as AU
    from . import brief_refresh as BR
    from . import current_status as CS
    A = c.get("auto_refresh") or {}
    mx = A.get("max_pages") or {}
    mx = mx.get("value") if isinstance(mx, dict) else mx
    hold = A.get("rounds_hours") or {}
    hold = hold.get("value") if isinstance(hold, dict) else hold
    asked = [n for p in CS.asked_places(question, cands, c) for n in p["names"]]
    _sp_names, sp_words = CS._open_species(question)
    pages = BR.targets(question, cands, now=now, env=env, asked_names=asked, species_words=sp_words, subjects=cond.get("subjects") or [],
                       max_pages=mx, hold_hours=hold, directory=A.get("dir") or "auto_refresh")
    order = {}
    for i, r in enumerate(cands):
        for n in [r.get("name"), *(r.get("merged_from") or [])]:
            if n and n not in order:
                order[n] = (r.get("rank") if r.get("rank") is not None else len(cands) + i, i)
    vc = _vc_targets(F_rows, order, now, env, {AU.url_key(p.get("url")) for p in pages})   # 本人の判断(2026-11-15 の 1): 承認済みの施設の情報ページ
    pages += sorted(vc, key=lambda p: order.get(p["name"], (len(cands) + 1, 0)))
    return pages[: mx] if mx else pages


def _notice_facts(F, cands, now, env, c):
    """資料の候補の、今も有効な通行止め・閉鎖・復旧中の公式の案内(記録の notice)を、答えに必ず添える安全の事実にする。
    名所と発信元ごとに、案内の日付がいちばん新しい 1 件だけを見る。それが解除の案内なら添えない。古い案内(max_age_days より前)も添えない。
    語と日数は guide_mode.yaml の must_attach。"""
    from . import observations as O
    M = c.get("must_attach") or {}
    if not M.get("enabled"):
        return
    names = [(r["name"], n) for r in cands for n in [r.get("name"), *(r.get("merged_from") or [])] if n]
    if not names:
        return
    for subject in ("autumn_leaves", "flowers", "birds"):
        recs = [r for r in O.read_records(subject, env, include_detail=True)
                if r.get("notice") and r.get("source_class") == "official"
                and any(w in r["notice"] for w in [*M["words"], *M["lifted_words"]])]
        if not recs:
            continue
        places = O.all_candidates(subject) if any(r.get("spot") for r in recs) else []      # 名所の一覧は、場所 id の記録があるときだけ要る
        by_spot = {x["id"]: O._name_keys(x) for x in places}
        latest = {}
        for r in recs:
            keys = set(by_spot.get(r.get("spot")) or []) | {O._key(r.get("name"))}
            hit = next((shown for shown, n in names if O._key(re.sub(r"[(（].*$", "", n)) in keys or O._key(n) in keys), None)
            if hit is None:
                continue
            day = str(O.state_date_of(r) or r.get("read_at") or "")[:10]
            k = (hit, r.get("publisher"))
            if k not in latest or (day, r.get("read_at") or "") >= latest[k][0]:
                latest[k] = ((day, r.get("read_at") or ""), r)
        for (name, _pub), ((day, _at), r) in latest.items():
            if any(w in r["notice"] for w in M["lifted_words"]):
                continue
            if not day or not 0 <= (now.date() - date.fromisoformat(day)).days <= M["max_age_days"]["value"]:
                continue
            content = M["line"].format(name=name, notice=r["notice"], md=_md(day))
            if F.add("safety", content, place=name, source=r.get("publisher"), url=r.get("url"), source_class="official",
                     observed=day, read_at=r.get("read_at"), extra={"must_attach": True}) is None:
                continue


MOUNTAIN_NOTICES_SCHEMA = "ikimono-mountain-notices/1"


def mountain_notices(now, env=None, sites=None):
    """山(sites.yaml)の、今も有効な通行止め・閉鎖・復旧中の公式の案内だけ(2026-12-27 本人の指示。ビヨリコンシェルの山だけの質問用。guide mountain-notices)。
    資料と同じ決まり(_notice_facts: いちばん新しい公式の案内・解除と古いものは入れない)で、手元の記録を読むだけ。通信しない・書き込まない。
    sites: 山の ID(m029 など)の一覧。None なら全部。案内の無い山は出さない(「通行止めが無い」という意味ではない)。
    → {schema, now, facts: 資料と同じ形の安全の事実, candidates: 案内のある山の名前と mountain_site_ref}。"""
    c, ix = cfg(), _place_index()
    prefix = c["concierge_fields"]["mountain_site_ref_prefix"]
    cands = []
    for name, ref in ix["mountains"].items():
        if sites is not None and ref.removeprefix(prefix) not in sites:
            continue
        ids = [i for g in _mountain_groups(ref, ix) for i in g]
        linked = [(ix["catalog"].get(i) or ix["spots"].get(i) or {}).get("name") for i in ids]
        cands.append({"name": name, "merged_from": [n for n in linked if n], "mountain_site_ref": ref})
    F = _Facts(c, _pending_urls())
    _notice_facts(F, cands, now, env, c)
    have = {r["place"] for r in F.rows}
    return {"schema": MOUNTAIN_NOTICES_SCHEMA, "now": now.isoformat(), "facts": F.rows,
            "candidates": [{"name": x["name"], "mountain_site_ref": x["mountain_site_ref"]} for x in cands if x["name"] in have]}


def _month_list_facts(F, question, cond, cands, now, env, c):
    """月別の花の一覧に名前が載るだけの記録(listed_months)を、そのとおりの文の事実にする(対象の日の月が一覧にあるものだけ)。
    種を挙げた質問は聞かれた花のもの、ほかは資料の候補の名所のものだけ。例年の時期にも今の状態にもしない。"""
    from . import current_status as CS
    from . import observations as O
    M = c.get("month_list") or {}
    if not M.get("enabled"):
        return
    names, words = CS._open_species(question)
    if not names and cond.get("subjects") and not set(cond["subjects"]) & {"flowers"}:
        return
    near = {O._key(n) for r in cands for n in [r.get("name"), *(r.get("merged_from") or [])] if n}
    month = _target_day(cond, now).month
    seen = set()
    for r in O.read_records("flowers", env):
        months = r.get("listed_months")
        if not months or month not in months:
            continue
        hit = any(w in (r.get("kind") or "") for w in words) if names else O._key(r.get("name")) in near
        key = (r.get("name"), r.get("kind"), r.get("url"))
        if not hit or key in seen:
            continue
        seen.add(key)
        F.add("other", M["line"].format(name=r.get("name") or "", kind=r["kind"], publisher=r.get("publisher") or "",
                                        months="・".join(f"{m}月" for m in sorted(months))),
              place=r.get("name"), source=r.get("publisher"), url=r.get("url"), source_class=r.get("source_class"),
              read_at=r.get("read_at"), extra={"month_list": ",".join(str(m) for m in sorted(months))})


def _target_day(cond, now):
    try:
        return date.fromisoformat(((cond.get("periods") or [[None]])[0] or [None])[0])
    except (TypeError, ValueError, IndexError):
        return now.date()


def _mark_stale(rows, cond, now, c):
    """段階85 第1部: 現況の日付が対象の日より stale_days 日以上前の事実に、古さの印(fields.stale_days)。"""
    A = c.get("auto_refresh") or {}
    lim = A.get("stale_days") or {}
    lim = lim.get("value") if isinstance(lim, dict) else lim
    if not lim:
        return
    day = _target_day(cond, now)
    for f in rows:
        if f.get("kind") != "current" or not f.get("observed"):
            continue
        try:
            d = (day - date.fromisoformat(str(f["observed"])[:10])).days
        except ValueError:
            continue
        if d >= lim:
            f.setdefault("fields", {})["stale_days"] = d


def attach_refresh(doc, result, c=None):
    """段階85 第1部: 自動の読み直しの結果を資料に入れる(読み直せなかったページは「足りないもの」に・内容が変わったページは節に)。"""
    c = c or cfg()
    L = c["auto_refresh"]["lines"]
    doc["auto_refresh"] = result
    miss = []
    for p in result.get("pages") or []:
        md = _md(p.get("current_date")) if p.get("current_date") else "前回"
        if p["result"] == "failed":
            miss.append(L["failed"].format(name=p.get("name"), publisher=p.get("publisher") or "", md=md))
    doc["missing"] = list(doc.get("missing") or []) + [m for m in miss if m not in (doc.get("missing") or [])]
    return doc


def build_refreshed(question, *, now, env=None, prev=None, http_get=None, clock=None, sleep=None, origin=None, no_refresh=False,
                    inat_get=None):
    """段階85 第1部: 資料を作り、資料に入る候補の現況のページを読み直す(有効期間切れ・上限つき)。記録が変わったら作り直す。
    no_refresh(ask brief --no-refresh。2026-12-01): 読み直さない(通信の入口を呼ばない)。auto_refresh は通信しないときと同じ形で、
    refused に引数で切ったことを入れる。origin: 引数の出発地(build と同じ)。
    野鳥の集計(2026-12-15。本人の決定。12/15 の報告 9章 2番): 計画の型の質問で野鳥の集計が古ければ、ask の手順と同じく
    1 回 inat_refresh.max_requests_per_question まで取り直す(段階38)。no_refresh のときは取り直さない。inat_get: テストの偽の取得。"""
    from . import auto_refresh as AU
    c = cfg()
    bird = None if no_refresh else {k: v for k, v in (("http_get", inat_get), ("sleep", sleep)) if v is not None}
    if bird is not None:                                 # 作り直した資料(同じ質問の前の資料が open_once_hours の中にある)では取り直さない(1 問で上限まで)
        from . import current_status as CS
        from . import species_alias
        if CS.previous_brief({"question": species_alias.normalize(question)[0], "id": None, "now": now.isoformat()}, env, c):
            bird = None
    doc = build(question, now=now, env=env, prev=prev, origin=origin, bird_refresh=bird)
    if not (c.get("auto_refresh") or {}).get("enabled") or not doc.get("refresh_pages"):
        return _rebuilt_missing(doc, env, c)
    kw = {k: v for k, v in (("clock", clock), ("sleep", sleep)) if v is not None}
    if no_refresh:
        kw["refuse"] = c["auto_refresh"]["lines"]["no_refresh"]
    res = AU.run(doc["refresh_pages"], now=now, env=env, http_get=http_get, **kw)
    if AU.needs_rebuild(res):
        doc = build(question, now=now, env=env, prev=prev, origin=origin)
    return _rebuilt_missing(attach_refresh(doc, res, c), env, c)


def _rebuilt_missing(doc, env, c):
    """2026-12-03 第1部 5: 前の資料で読み直して記録した URL が、作り直した資料の事実に 1 件も無ければ「足りないもの」に出す。"""
    from . import current_status as CS
    line = CS.rebuilt_missing(doc, env, c)
    if line and line not in (doc.get("missing") or []):
        doc["missing"] = list(doc.get("missing") or []) + [line]
    return doc


def _card_row(r, cid, link, c, where=None):
    src = r.get("source") or {}
    facts = [seireki(x) for x in r.get("facts") or []]
    return {"id": cid, "title": r.get("title"), "category": r.get("category"), "place": r.get("place"), "link": link,
            "narrative": r.get("narrative"), "where": where or _where(r), "facts": facts, "months": (r.get("condition") or {}).get("months"),
            "confidence": r.get("confidence"), "source": src.get("name"), "url": src.get("url"), "checked_on": src.get("checked_on"),
            "source_class": _source_class(src.get("url")), "values": values(" ".join(facts), c)}


def word_hit(w, text, c=None):
    """段階83: 語が文にあるか。都県の名前(「神奈川」の「川」)と、カタカナ語の途中(「カワセミ」の「セミ」)の一致は数えない。"""
    c = c or cfg()
    t = re.sub(c["calendar"]["place_names_re"], "", text or "")
    if re.fullmatch(r"[ァ-ヶー]+", w):
        return bool(re.search(r"(?<![ァ-ヶー])" + re.escape(w) + r"(?![ァ-ヶー])", t))
    return w in t


def is_open_question(question, cond, towns=(), areas=(), c=None):
    """段階83 第3部: 場所や種を決めない質問(「今の見頃のものを教えて」「近くの公園で何が見られる?」「冬の雑木林の楽しみ方を教えて」)。"""
    c = c or cfg()
    from . import guide_materials as GM
    C = c["calendar"]
    if (cond.get("route") or "") in C["skip_routes"] or towns or areas or cond.get("area_names"):
        return False
    if GM.species_match_words(question):
        return False
    return any(w in question for w in C["open_words"]) or any(word_hit(w, question, c) for ws in C["env_words"].values() for w in ws)


def question_environments(question, cands=(), c=None):
    """質問(なければ選んだ候補の名前)の語 → 季節の暦の環境の一覧。"""
    c = c or cfg()
    C = c["calendar"]

    def envs(text):
        out, rest = [], re.sub(C["place_names_re"], "", text or "")
        for env, ws in C["env_words"].items():
            hit = next((w for w in ws if word_hit(w, rest, c)), None)
            if hit:
                out.append(env)
                rest = rest.replace(hit, "")
        return out
    got = envs(question)
    if got:
        return got
    names = " ".join(r["name"] for r in cands if r.get("chosen"))
    return envs(names)


def _calendar_months(question, months, c):
    qm = question_month(question, c)
    if qm:
        return [qm]
    for season, ms in c["calendar"]["season_months"].items():
        if f"{season}の" in question:
            return list(ms)
    return list(months or [])


def calendar_cards(question, cond, cands, months, c, open_q, start=0, shown=None, have_titles=()):
    """段階83 第3部: 対象の月・環境に合う季節の暦のカード(場所や種を決めない質問は max_cards_open、ほかは max_cards)。"""
    from . import knowledge as K
    C = c["calendar"]
    if (cond.get("route") or "") in C["skip_routes"]:
        return []
    try:
        rows = [r for r in (shown if shown is not None else K.calendar_pool()) if r.get("calendar")]
    except (OSError, ValueError):
        return []
    rows = [r for r in rows if r.get("title") not in set(have_titles or ())]      # 資料にすでにあるカードは足さない
    ms = _calendar_months(question, months, c)
    envs = question_environments(question, cands, c)
    if not envs and not open_q:
        return []
    hits = [r for r in rows if set((r["calendar"].get("months") or [])) & set(ms) and (not envs or r["calendar"].get("environment") in envs)]
    from . import seasonal_obs as SO
    subs = SO.subcategories()                             # 段階84: 分けた虫(トンボ・チョウ)は、親の分類(虫)の暦の対象
    want = [t for cid in seasonal_categories(question, cond) for t in (C.get("category_targets") or {}).get(subs[cid][0] if cid in subs else cid, [])]
    if want and len(seasonal_categories(question, cond)) < len(SO.load_policy()["categories"]):   # 段階83: 虫・鳥など種類を聞く質問は、その対象の暦だけ
        hits = [r for r in hits if r["calendar"].get("target") in want]
    autumn = [t for w, ts in (C.get("word_targets") or {}).items() if w in question for t in ts]
    if autumn:                                             # 紅葉の質問は木の葉や実の暦だけ
        hits = [r for r in hits if r["calendar"].get("target") in autumn]
    order = {e: i for i, e in enumerate(envs or C["environments"])}
    hits.sort(key=lambda r: (order.get(r["calendar"].get("environment"), len(order)), r.get("title") or ""))
    picked, seen_env = [], {}
    limit = C["max_cards_open"] if open_q else C["max_cards"]
    for r in hits:                                     # 同じ環境ばかりにしない(環境ごとに順に 1 枚ずつ)
        seen_env.setdefault(r["calendar"].get("environment"), []).append(r)
    while len(picked) < limit and any(seen_env.values()):
        for env in sorted(seen_env, key=lambda e: order.get(e, len(order))):
            if seen_env[env] and len(picked) < limit:
                picked.append(seen_env[env].pop(0))
    return [_card_row(r, f"K{start + i + 1:03d}", C["link"], c, where=(r["calendar"].get("where") or r["calendar"].get("environment")))
            for i, r in enumerate(picked)]


def tale_cards(question, cond, cands, sprows, c, start=0, shown=None):
    """段階83 第4部: 小話のカード(質問・選んだ候補・種の名所の種と場所の名前に当たるもの。1 枚まで)。"""
    from . import knowledge as K
    T = c["tale"]
    if (cond.get("route") or "") in T["skip_routes"]:
        return []
    try:
        rows = [r for r in (shown if shown is not None else K.load_shown(include_special=True)) if r.get("tale")]
    except (OSError, ValueError):
        return []
    words = [question] + [r["name"] for r in cands if r.get("chosen")][:3]
    from . import guide_materials as GM
    spw = GM.species_match_words(question)
    best = []
    for r in rows:
        allnames = [n for n in [r.get("subject"), r.get("place"), *(r.get("subject_aliases") or []), *(r.get("place_aliases") or [])] if n]
        names = [n for n in allnames if len(n) >= 2]
        score = sum(3 if n in question else 1 for n in names if any(n in w for w in words))
        if not score and spw and species_hit(spw, question, c) and species_hit(spw, " ".join(allnames), c):   # 「桜」「梅」(1 文字の種。梅雨は数えない)
            score = 3
        if score:
            best.append((-score, r.get("title") or "", r))
    best.sort(key=lambda x: x[:2])
    return [_card_row(r, f"K{start + i + 1:03d}", T["link"], c) for i, (_s, _t, r) in enumerate(best[: T["max_cards"]])]


def _seasonal_region(cond, cands, c):
    """段階83 第2部: 観察記録の集計の地域の組。場所を挙げた質問(エリア・地域・市区町村)は候補(選んだもの → すべて)の都県で多い組、
    場所を挙げない質問と候補のないときは出発地の都県の組(候補の名所の都県に引っぱられない)。"""
    from collections import Counter
    if not (cond.get("area_names") or cond.get("region") or cond.get("_towns")):
        return _group_of(_origin_pref(cond.get("origin")), c)
    for pool in ([r for r in cands if r.get("chosen")], cands):
        groups = Counter(g for g in (_group_of(r.get("prefecture"), c) for r in pool) if g)
        if groups:
            return groups.most_common(1)[0][0]
    return _group_of(_origin_pref(cond.get("origin")), c)


def question_month(question, c=None):
    """段階83: 質問の「2月の」「5月に」のような月(1〜12)。なければ None。"""
    c = c or cfg()
    m = re.search(c["calendar"]["month_re"], question or "")
    if not m:
        return None
    v = int(unicodedata.normalize("NFKC", m.group(1)))
    return v if 1 <= v <= 12 else None


def _seasonal_date(cond, now, question=None):
    """観察記録の対象の日。質問に月があれば、その月(今月より前なら来年)の中ほどの日。なければ質問の対象の日。"""
    qm = question_month(question) if question else None
    if qm:
        y = now.year + (1 if qm < now.month else 0)
        return date(y, qm, cfg()["calendar"]["month_mid_day"])
    for per in cond.get("periods") or []:
        for d in per or []:
            try:
                return date.fromisoformat(str(d)[:10])
            except ValueError:
                continue
    return now.date()


def seasonal_categories(question, cond, sp=None):
    """質問の語 → 観察記録の分類の一覧。分類の語がなければすべて。紅葉だけの質問・種や名所を決めた経路では空。"""
    from . import seasonal_obs as SO
    sp = sp or SO.load_policy()
    B = sp["brief"]
    if (cond.get("route") or "") in (B.get("skip_routes") or []):
        return []
    hit = [cid for cid, ws in B["category_words"].items() if any(word_hit(w, question) for w in ws)]
    if hit:
        return hit
    if (cond.get("subjects") or []) == ["autumn_leaves"] or ("紅葉" in question and not hit):
        return []
    return [x["id"] for x in sp["categories"]]


def seasonal_rows(question, cond, cands, now, env, c):
    """段階83 第2部: 資料の節「例年この時期の観察記録」の行(分類ごとに 1 行、[O001]…)。集計がなければ空。"""
    from . import seasonal_obs as SO
    sp = SO.load_policy()
    cats = seasonal_categories(question, cond, sp)
    if not cats:
        return []
    envs = question_environments(question, (), c)
    gname = next((sp["brief"]["env_regions"][e] for e in envs if e in (sp["brief"].get("env_regions") or {})), None)         if not (cond.get("area_names") or cond.get("region") or cond.get("_towns")) else None
    gname = gname or _seasonal_region(cond, cands, c)
    reg = SO.region(gname, sp) if gname else None
    if not reg:
        return []
    d = _seasonal_date(cond, now, question)
    asked = [ms for season, ms in c["calendar"]["season_months"].items() if f"{season}の" in question]
    if asked and not any(d.month in ms for ms in asked):     # 「冬の雑木林」を 11 月に聞かれたとき: 対象の日の記録は聞かれた季節の話ではない
        return []
    win = SO.species_window(reg["id"], d, env, sp)
    if not win:
        return []
    B = sp["brief"]
    n = SO._v(B["max_per_category"])
    years = win.get("years") or []
    ytxt = f"過去{len(years)}年({years[0]}〜{years[-1]}年)" if years else ""
    wtxt = SO.weeks_text(d, win["weeks"], sp) or ""
    from . import guide_materials as GM
    spw = GM.species_match_words(question)
    if spw:                                                # 種を挙げた質問: その種を含む分類だけ(なければ入れない)
        cats = [cid for cid in cats if any(species_hit(spw, r["name"], c) for r in win["categories"].get(cid) or [])]
    subs = SO.subcategories(sp)
    if len(cats) < len(sp["categories"]) and any(s in win["categories"] for s in subs):   # 段階84 第1部 D: 虫を聞いた質問は トンボ・チョウ・そのほか に分ける
        SW = B.get("subcategory_words") or {}
        out_c = []
        for cid in cats:
            kids = [k["id"] for k in (sp.get("subcategories") or {}).get(cid) or []]
            if kids:
                said = [k for k in kids if any(word_hit(w, question) for w in SW.get(k) or [])]
                out_c += said or kids
            else:
                out_c.append(cid)
        cats = out_c
        if spw:                                            # 種を挙げた質問: 分けたあとも、その種を含む行だけ
            cats = [cid for cid in cats if any(species_hit(spw, r["name"], c) for r in win["categories"].get(cid) or [])]
    out = []
    rname = SO.region_label(reg)
    for cid in cats:
        allrows = win["categories"].get(cid) or []
        asked = [r for r in allrows if spw and species_hit(spw, r["name"], c)]
        rows = (asked + [r for r in allrows if r not in asked])[:n]   # 段階84: 聞かれた種は上位8種の外でも行の先頭に
        label = SO.category_label(cid, sp)
        if not rows and cid in subs and not spw:         # 段階84 第1部 D: 分けたトンボ・チョウの行は、上位にないことが分かる形で出す
            content = B["few_line"].format(region=rname, label=label, weeks=wtxt, years=ytxt, top=SO._v(sp["top_n"]))
        elif not rows:
            continue
        else:
            items = [B["species_item"].format(name=r["name"], count=r["count"],
                                              flower=B["flower_part"].format(n=r["flower"]) if r.get("flower_usable") else "") for r in rows]
            content = B["line"].format(region=rname, label=label, weeks=wtxt, years=ytxt, species="、".join(items))
        out.append({"id": f"O{len(out) + 1:03d}", "kind": "seasonal_obs", "kind_label": B["kind_label"], "category": cid,
                    "region": rname, "content": content, "species": [r["name"] for r in rows],
                    "flowering": [r["name"] for r in rows if r.get("flower_usable")],
                    "values": values(content, c), "source": B["source_name"], "source_class": None, "url": B["source_url"],
                    "fetched_at": win.get("fetched_at"), "complete": win.get("complete")})
    return out


def form_photos(question, env=None):
    """段階82 の続き(本人の判断 2026-11-13 の 5): 聞かれた種の、季節の姿の写真(写真の対応表の「チングルマ(綿毛)」のような
    「種の名前(姿)」の項目)のうち、点検で可の写真があるもの → [{name, species, word}]。答えに姿の語(綿毛)を書くと、ページに載る。"""
    from . import guide_materials as GM
    from . import guide_photos as GPh
    sps = set(GM.species_names(question))
    if not sps:
        return []
    out = []
    try:
        table = GPh.load_table(env) if env else GPh.load_table()
    except (OSError, ValueError):
        return []
    for n, r in table.items():
        m = re.match(r"^(.+?)\((.+)\)$", n)
        if m and m.group(1) in sps and GPh.checked_ok(r["taxon_id"], env) and GPh.load_photo(r["taxon_id"], env):
            out.append({"name": n, "species": m.group(1), "word": m.group(2)})
    return out


def _card_question(question):
    """段階82 第1部 6: カードを引く文。質問の種の名前が漢字・ひらがな(「紫陽花」「すいせん」)のとき、カタカナの名前を後ろに添える
    (カードは種の語をカタカナで探すので、書き方でカードが減らないように)。"""
    from . import season_place as SP
    from . import species_alias as SA
    al = (SP.cfg().get("guide_page") or {}).get("aliases") or {}
    groups = SA.word_groups()
    q = question
    for n in SA.species_in(question):
        k = al.get(n, n)
        if k in q or not re.fullmatch(cfg()["species_word_re"], k):   # カタカナ 3 字以上の名前だけ(ウメ・フジは今までどおり)
            continue
        for w in sorted(groups.get(n, {n}), key=len, reverse=True):   # 漢字・ひらがなの書き方をカタカナの名前に置き換える(「彼岸花」の「花」で花の一般の話を引かない)
            if w and w != k and w in q:
                # 場所の名前の一部(「本埜白鳥の郷」「犀川白鳥湖」)は置き換えない: 前が漢字・カタカナの字か、後ろが場所の語のもの
                q = re.sub(r"(?<![一-龥々ァ-ヶー])" + re.escape(w) + r"(?!の郷|湖|沼|橋|公苑|公園|池)",
                           lambda m: m.group(0) if SA.in_place_name(m.string, m.start(), m.end()) else k, q)
                break
    return q


def _asked_themes(question):
    from . import knowledge as K
    from . import species_alias as SA
    tc = K.themes_cfg()
    return [t for t in tc["themes"] if t["name"] in (tc.get("species_themes") or []) and t["name"] in SA.species_in(question)]


def _theme_card_filter(cards, question):
    """段階82 第3部 2: 質問にテーマ(themes.yaml の species_themes。苔)があるとき、テーマの語を含むのにそのテーマの話ではないカード
    (「コケや海藻の芽を食べる」が 1 行だけのミユビシギのカード)を落とす。テーマの語を含まないカードはそのまま。"""
    from . import knowledge as K
    tc = K.themes_cfg()
    asked = _asked_themes(question)
    if not asked:
        return cards
    keep = []
    for k in cards:
        blob = " ".join([k.get("title") or "", k.get("subject") or ""] + list(k.get("facts") or []))
        if any(any(w in blob for w in t["words"]) and t["name"] not in (k.get("themes") or K.themes_of(k, tc)) for t in asked):
            continue
        keep.append(k)
    return [{**k, "id": f"K{i + 1:03d}"} for i, k in enumerate(keep)]


def _birds_without_places(question):
    """質問に出た鳥のうち、名所カタログに無いもの(season_place の known_birds)の和名。"""
    from . import season_place as SP
    return [n for _i, n in sorted(SP._known_birds(question))]


def _same_distance(targets, cands):
    """最初に読むページの一覧の距離を、同じ名前の候補の距離にそろえる(境川遊水地公園が、候補では 15km・一覧では 2km と出た)。
    名前が同じときだけ(部分の一致では合わせない)。候補に距離が無ければ何もしない。"""
    km = {r["name"]: r["distance_km"] for r in cands or [] if r.get("name") and r.get("distance_km") is not None}
    for t in targets or []:
        for x in t.get("read_first") or []:
            if x.get("name") in km and x.get("km") is not None:
                x["km"] = km[x["name"]]


def _species_without_cards(question, cards):
    """段階82 第2部: 質問の種のうち、その種の書き方が題・主題・事実に出るカードが 1 枚もないもの(仲間の総称は除く)。"""
    from . import species_alias as SA
    groups = SA.word_groups()
    skip = set(cfg()["species_traits"].get("group_words") or [])
    out = []
    for sp in SA.species_in(question):
        if sp in skip:
            continue
        ws = groups.get(sp, {sp})
        if not any(any(w in " ".join([k.get("title") or "", k.get("subject") or ""] + list(k.get("facts") or [])) for w in ws) for k in cards or []):
            out.append(sp)
    return out


def _dist(r):
    if r.get("distance_text"):
        return r["distance_text"]
    return f"直線で約{r['distance_km']}km" if r.get("distance_km") is not None else "距離は未計算"


def _loc(r):
    """段階80 E(提案11): 候補の場所の書き方(都県と市町村)。名所の名前が都県・市町村の名前で始まるときは重ねない
    (「埼玉県立自然の博物館(埼玉県…)」→「埼玉県立自然の博物館(長瀞町…)」)。"""
    name = r.get("name") or ""
    pref, city = r.get("prefecture") or "", r.get("city") or ""
    pref_stem = re.sub(r"(都|道|府|県)$", "", pref)
    city_stem = re.sub(r"(市|町|村|区)$", "", city)
    if pref and name.startswith(pref_stem):
        pref = ""
    if city and city_stem and name.startswith(city_stem):
        city = ""
    return f"{pref}{city}"


def _cand_md(r):
    """候補の 1 行(資料の Markdown の「候補と順位」と「聞かれた山の名所」で同じ文)。"""
    from . import page_tiers as PT
    outlook = PT.outlook_text(r)
    why = "、".join(x for x in [outlook, r.get("phrase") if outlook == r.get("outlook") else None, *(r.get("reasons") or [])] if x)      # 見込みの文を置き換えた行には、元の見込みの言い回しも書かない
    if r.get("rank") is None and r.get("basis") == "current":   # 第8部の続き: 手元の今年の現況から足した候補(開いた質問)を「例年の目安」と書かない
        st = "・".join(x for x in (r.get("current_state"), _md(r["current_date"]) + "時点" if r.get("current_date") else "") if x)
        return (f"- [{r.get('subject') or ''}・今年の現況あり・{r.get('group') or ''}] {r['name']}({_loc(r)} {_dist(r)})"
                + (f"・{st}" if st else "") + "・" + "、".join(r.get("reasons") or []))
    if r.get("rank") is None:
        N = cfg().get("named_place") or {}
        tag = N["tag"] if N and r.get("basis") == "town" and r.get(N["mark_key"]) == N["mark_value"] else "種の名所" if r.get("basis") == "species" else "季節の目玉" if r.get("basis") == "highlight" else "例年の目安"
        return (f"- [{tag}・{r.get('group') or ''}] {r['name']}({_loc(r)} {_dist(r)})"
                + (f"・{r['theme']}" if r.get("theme") else "") + (f"・{r['note']}" if r.get("note") else "")
                + (cfg()["reserve"]["obs_ref"].format(ids="・".join(r["seasonal_obs_ids"])) if r.get("seasonal_obs_ids") else ""))
    return (f"{r['rank']}. [{r.get('subject') or ''}{'・今年の現況あり' if r.get('basis') == 'current' else '・例年の目安'}] {r['name']}({_loc(r)} {_dist(r)}・点 {r.get('score')}・"
            f"{PT.chosen_text(r) if r['chosen'] else '選ばなかった: ' + (r.get('not_chosen_reason') or '点数が下')}) {why}"
            + (cfg()["reserve"]["obs_ref"].format(ids="・".join(r["seasonal_obs_ids"])) if r.get("seasonal_obs_ids") else ""))


def _fact_md(f):
    """事実の 1 行(資料の Markdown の「確かめた事実」と「聞かれた山の名所」で同じ文)。"""
    src = f"{f.get('source') or '出典名なし'}・{'公式' if f.get('source_class') == 'official' else '公式ではない' if f.get('source_class') == 'user' else 'その他' if f.get('source_class') else '区分なし'}"
    when = "・".join(x for x in (f"観測 {f['observed']}" if f.get("observed") else "", f"取得 {f['read_at'][:10]}" if f.get("read_at") else "") if x)
    if (f.get("fields") or {}).get("stale_days"):                # 段階85 第1部: 現況の古さの印
        when = "・".join(x for x in (when, cfg()["auto_refresh"]["lines"]["stale_mark"].format(days=f["fields"]["stale_days"])) if x)
    return f"- [{f['id']}] {f['kind_label']}: {f['content']}({src}{'・' + when if when else ''}){' ' + f['url'] if f.get('url') else ''}"


def answer_notice(question, targets, now, env=None, c=None):
    """返事の反映2 の 1・2: 利用者への予告の 1 行(質問ごとに 1 回。続けての質問も)。→ {kind: search / local / rebuilt, text}。
    調べる対象があれば検索ありの文、無ければ手元の情報の文。同じ質問を少し前に調べた(作り直した資料)なら rebuilt(もう書かない)。"""
    c = c or cfg()
    N = c.get("notice") or {}
    if not N.get("enabled"):
        return None
    from . import current_status as CS
    if CS.searched_recently(question, now, env, c=c) or _researched_recently(question, now, env, c):
        kind = "rebuilt"
    elif targets:
        kind = "search"
    else:
        kind = "local"
    return {"kind": kind, "text": notice_texts(question, c).get(kind)}


def notice_texts(question, c=None):
    """指示書 weekend-page-sections 第7部(2026-12-04): 予告の文の表。写真つきのページ(Artifact)を頼んだ質問は、ページを作って公開する分の目安の文(notice.texts_page)。"""
    c = c or cfg()
    N = c.get("notice") or {}
    q = (question or "").lower()
    if any(w.lower() in q for w in N.get("page_words") or []):
        return {**N["texts"], **(N.get("texts_page") or {})}
    return N["texts"]


def _researched_recently(question, now, env, c):
    from . import current_status as CS
    from . import research as RS
    return RS.already_researched(question, now, env, hours=CS.open_once_hours(c))


def pending_sections(doc):
    """予告の前に片づける節(2026-12-03 第1部): [("refresh", 読み直して変わったページの数), ("research", 調べる対象の数)]。
    資料の Markdown にその節が出る条件(render_md)と同じ。予告を止めるのは「読み直したページ」があるときだけ(holds_notice)。"""
    from . import current_status as CS
    out = []
    n = len(CS.changed_pages(doc))
    if n:
        out.append(("refresh", n))
    n = len((doc.get("research") or {}).get("targets") or [])
    if n:
        out.append(("research", n))
    return out


def holds_notice(doc):
    """予告を止める節があるか(2026-12-03 利用者の決定 1): 「読み直したページ」があるときだけ。
    「調べる」だけが残る資料では、検索の前に予告を出す(予告が早すぎた件の直しは「読み直したページ」で保つ)。"""
    from . import current_status as CS
    return bool(CS.changed_pages(doc))


def _with_given(notice, question, now, env, c, bid):
    """調べたあとに作り直した資料(kind: rebuilt)に、この答えの流れで予告をもう出したか(given)を添える。
    予告は 1 つの質問で 1 回まで(コンシェルの docs/wait-notice.md 7 章 決まり 1・2 章 2)。数える時間は調べた印と同じ open_once_hours。"""
    if notice and notice.get("kind") == "rebuilt":
        notice = dict(notice, given=notice_given_before(question, now, env, c, bid))
    return notice


def research_mark_times(question, now, env=None, c=None):
    """同じ質問の「調べた印」の時刻(open_once_hours の中。作り直しの資料 kind: rebuilt を決める印と同じ 2 つ):
    ask research searched の印(current_status)と、ask research fetch で調べた質問(research の questions)。"""
    from . import current_status as CS
    from . import research as RS
    win = timedelta(hours=CS.open_once_hours(c))
    out = []
    for r in CS._searched_rows(env):
        if r.get("question") == question:
            try:
                out.append(datetime.fromisoformat(r["at"]))
            except (KeyError, TypeError, ValueError):
                pass
    d = RS.rdir(env) / "questions"
    for q in (d.glob("*.json") if d.exists() else []):
        try:
            st = json.loads(q.read_text(encoding="utf-8"))
            if st.get("question") == question:
                out.append(datetime.fromisoformat(st.get("first_at") or st.get("tried_at") or ""))
        except (OSError, ValueError, TypeError):
            continue
    return sorted(t for t in out if abs(now - t) <= win)


def notice_given_before(question, now, env=None, c=None, bid=None):
    """この答えの流れで予告をもう出したか(2026-12-03 利用者の決定: 決めてほしいこと 1 のイ)。
    数えるのは、最後の「調べた印」より前の、同じ質問の資料(open_once_hours の中。同じ id の資料は数えない)だけ。
    印のあとに同じ質問の資料がもうある(調べたあとの作り直しを済ませた)なら、この資料は新しい質問として数え、予告を出す。"""
    from . import current_status as CS
    d = brief_dir(env)
    marks = research_mark_times(question, now, env, c)
    if not marks or not d.exists():
        return False
    past = [t for t in marks if t <= now]
    mark = past[-1] if past else marks[-1]
    lo = now - timedelta(hours=CS.open_once_hours(c))
    before = after = False
    for day in {now.date(), lo.date()}:
        for p in d.glob(f"b{day.strftime('%Y%m%d')}-*.json"):
            if p.stem == bid:
                continue
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
                t = datetime.fromisoformat(doc.get("now"))
            except (OSError, ValueError, TypeError):
                continue
            if doc.get("question") != question or not (lo <= t <= now):
                continue
            if t > mark:
                after = True
            elif notice_text(doc, c):
                before = True
    return before and not after


def notice_text(doc, c=None):
    """この資料で出す予告の文(None: 出さない。「読み直したページ」が残っている資料・予告をもう出した作り直しの資料・予告を切った設定)。
    2026-12-03 利用者の決定: 1「調べる」だけが残る資料は検索の前に検索ありの文 2 調べたあとに作り直した資料ではじめて出すときは rebuilt_text の文。"""
    c = c or cfg()
    N = c.get("notice") or {}
    n = (doc.get("research") or {}).get("notice")
    if not N.get("enabled") or not n or holds_notice(doc):
        return None
    if n.get("kind") == "rebuilt":
        if n.get("given"):
            return None
        T = notice_texts(doc.get("question"), c)
        if (doc.get("research") or {}).get("targets"):
            return T["search"]
        return T.get(N.get("rebuilt_text") or "local")
    return n.get("text") or ""


def notice_md_line(doc, c=None):
    """資料の Markdown の先頭の「予告」の行。2026-12-03 第1部: 「読み直したページ」の節があるあいだは「まだ出さない」の行。"""
    c = c or cfg()
    N = c.get("notice") or {}
    n = (doc.get("research") or {}).get("notice")
    if not N.get("enabled") or not n:
        return []
    if holds_notice(doc):                                 # 決めてほしいこと 3 のイ: 先に読み直したページだけを記録して作り直す(調べるは作り直した資料の予告のあと)
        research = (doc.get("research") or {}).get("targets")
        return [N["pending_line"] + (N["pending_research_note"] if research else "")]
    t = notice_text(doc, c)
    if n.get("kind") == "rebuilt":
        return [N["rebuilt_line"].format(text=t)] if t else [N["given_line"]]
    return [N["line"].format(text=t)]


def next_step_line(doc, c=None):
    """ask brief の標準出力の 4 行目「次にすること」(2026-12-03 第1部 1)。"""
    c = c or cfg()
    S = (c.get("notice") or {}).get("next_step") or {}
    if not S:
        return None
    if holds_notice(doc):
        pend = dict(pending_sections(doc))
        line = S["pending"].format(todo=S["todo_refresh"].format(n=pend["refresh"]))
        return line + (S["pending_research"].format(n=pend["research"]) if pend.get("research") else "")
    research = bool((doc.get("research") or {}).get("targets"))
    t = notice_text(doc, c)
    if t:
        return S["notice_research" if research else "notice"].format(text=t)
    if ((doc.get("research") or {}).get("notice") or {}).get("given") and (c.get("notice") or {}).get("enabled"):
        return S["given_research" if research else "given"]
    return S["plain"]


def render_md(doc):
    L = [f"# ガイドの資料 {doc['id']}", "", f"- 質問: {doc['question']}"]
    if doc.get("species_renamed"):                       # 段階82 第1部: 種の名前の読み替え
        L.append("- 種の名前: " + "・".join(f"{a} → {b}" for a, b in doc["species_renamed"]) + "(答えでは右の名前を使う)")
    if doc.get("previous"):
        L.append(f"- 前の質問: {doc['previous'].get('question')}(資料 {doc['previous'].get('id')})")
    d = doc["dates"]
    L += [f"- 今日: {d['today']} / 今週末: {'・'.join(d['this_weekend'])} / 来週末: {'・'.join(d['next_weekend'])}",
          f"- 対象の日: {' ; '.join('・'.join(p) for p in d.get('periods') or [])}" + ("(日付の指定なし・既定)" if d.get("defaulted_date") else ""),
          *_today_lines(d),
          *([cfg()["weekend_over"]["brief_line"].format(line=weekend_over_line(d))] if weekend_over_line(d) else []),
          f"- 質問の型: {doc.get('intent')} / 経路: {doc.get('route')} / 範囲: {doc.get('scope')} {doc.get('region') or ''} {'・'.join(doc.get('areas') or [])}",
          f"- 出発地: {doc.get('origin')}", *notice_md_line(doc), ""]
    if (doc.get("unread_sources") or {}).get("line"):      # 2026-12-07 夜 第7部 7-2
        L += [cfg()["research"]["unread"]["brief_line"].format(line=doc["unread_sources"]["line"]), ""]
    changed = [p for p in (doc.get("auto_refresh") or {}).get("pages") or [] if p.get("result") == "changed"]
    if changed:                                           # 段階85 第1部: 読み直して内容が変わった公式の現況(2026-12-03 第1部 2: 候補と順位より前)
        A = cfg()["auto_refresh"]["lines"]
        if any(p.get("center") for p in changed):
            L += [A["heading"], "", A["note"], A["vc_note"]]
        else:
            L += [A["heading"], "", A["note"]]
        if A.get("notice_note"):
            L.append(A["notice_note"])
        for p in changed:
            L.append(A["row"].format(name=p.get("name"), publisher=p.get("publisher") or "", url=p.get("url"),
                                     md=_md(p.get("current_date")) if p.get("current_date") else "前回", text_path=p.get("text_path")))
            if p.get("alt_text"):
                L.append(A["alt_note"])
        L.append("")
    if (doc.get("research") or {}).get("targets"):        # 2026-12-03 第1部 2: 「調べる」も候補と順位より前
        from . import research as RS
        L += RS.lines_for(doc["id"], doc["research"]["targets"]) + [""]
    am = doc.get("asked_mountain")
    if am:                                                # 2026-11-28: 聞かれた山の名所(候補の一覧・事実の一覧と同じ行を、そのまま先に並べる)
        A = cfg()["mountain_named_candidates"]["asked_section"]
        rows = {r["name"]: r for r in doc["candidates"]}
        fx = {f["id"]: f for f in doc["facts"]}
        L += [A["heading"], "", A["lead"], ""]
        for x in am["candidates"]:
            if x["name"] in rows:
                L.append(_cand_md(rows[x["name"]]))
            L += [_fact_md(fx[i]) for i in x.get("facts") or [] if i in fx]
        L.append("")
    if doc.get("asked_place"):
        L += _asked_place_md(doc, cfg())
    from . import current_status as CS
    from . import chance as CH
    from . import event_picks as EP
    from . import solo_watch as SW
    L += SW.md_lines(doc)                                  # 2026-12-23: 自分でできる観察
    L += EP.md_lines(doc)                                  # 2026-12-23: 参加できるイベント
    from . import swan_pick as SWP
    L += SWP.md_lines(doc)                                 # 2026-12-26: 冬の白鳥(候補。強制しない)
    L += CH.md_lines(doc)                                  # 2026-12-23: 条件がそろえば見られるもの
    L += CS.md_lines(doc, _fact_md)                        # 指示書 current-status 第 2〜5 部: 聞かれた名所の今年の現況(場所ごと・出どころごと。記録があるときだけ)
    L += CS.open_md_lines(doc, _fact_md)                   # 指示書 open-question-breadth 第 1 部: 開いた質問の手元の今年の現況(新しい順)
    if doc["candidates"]:
        L += ["## 候補と順位", ""]
        if doc.get("candidates_note"):
            L.append(doc["candidates_note"])
        for r in doc["candidates"]:
            L.append(_cand_md(r))
        L.append("")
    if doc.get("page_tiers"):                              # 2026-12-19 指示書 page-unify 2-2: ページの段と出さない場所(候補と順位のすぐ後)
        from . import page_tiers as PT
        L += PT.md_lines(doc)
        from . import year_end_open as YE
        L += YE.md_lines(doc)                              # 2026-12-26: 年末年始の開園(対象の日が年末年始のときだけ)
        from . import event_starts as ES
        L += ES.md_lines(doc)                              # 2026-12-27: これから始まる行事(あるときだけ)
    L += ["## 確かめた事実", ""]
    for f in doc["facts"]:
        L.append(_fact_md(f))
    if not doc["facts"]:
        L.append("(なし)")
    if doc.get("seasonal_obs"):                            # 段階83 第2部
        from . import seasonal_obs as SO
        B = SO.load_policy()["brief"]
        L += ["", B["heading"], "", f"({B['source_name']}。{B['note']})"]
        L += [B["group_note"].format(region=g) for g in dict.fromkeys(r.get("region") for r in doc["seasonal_obs"])
              if g and B.get("group_note") and SO.is_group_total(g)]     # 返事 2: 組の合計と分かる書き方
        L += [f"- [{r['id']}] {r['content']}" for r in doc["seasonal_obs"]]
    L += ["", "## 知識カード", ""]
    for k in doc["cards"]:
        L.append(f"- [{k['id']}] {k['title']}({k.get('link') or ''}・{k.get('category') or ''}・{k.get('where') or k.get('place') or ''}・{k.get('source')}・{k.get('checked_on')}に確認)")
        L += [f"  - {x}" for x in k["facts"]]
    if not doc["cards"]:
        L.append("(なし)")
    if doc.get("narrative") is not None:
        from . import guide_narrative as GN
        L += [""] + GN.render(doc["narrative"])
    if doc.get("photos"):                                   # 段階82 の続き: 種の季節の姿の写真(ページに載る)
        P = cfg()["form_photos"]
        L += ["", P["heading"], ""] + [P["line"].format(**p) for p in doc["photos"]]
    L += ["", "## 足りないもの", ""] + [f"- {x}" for x in doc["missing"] or ["(なし)"]]
    L += ["", "## 決まり", ""] + [f"- {x}" for x in doc["rules"]]
    return NL.join(L) + NL


def save(doc, env=None):
    d = brief_dir(env)
    d.mkdir(parents=True, exist_ok=True)
    jp, mp = d / f"{doc['id']}.json", d / f"{doc['id']}.md"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    mp.write_text(render_md(doc), encoding="utf-8")
    return jp, mp
