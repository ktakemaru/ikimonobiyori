"""段階81 第2部: 新しい形(ガイド)の答えの写真つきの単独 HTML ページ。

- 材料は直前の `ask verify --brief` が合格させた最終の文(logs/last_guide_answer.json)と、その資料(ask brief)だけ。
  今までの形の計画を作り直さない(答えと違う場所・順・現況がページに出ないように)。文は書き換えない(太字の印だけ外す)。
- 写真は、文に名前の出る種だけ(2026-12-12 続きから、名所の記録の種(facts.json の樹種・花の種類・公園の鳥)・代表の木は足さない)。
  その場所で撮られた写真ではない(注記を出す)。撮影者・ライセンスは answer_page と同じ表示。
- 写真の取得は確認なしで行う(承認B。上限・間隔・許可ホストは guide_photos の方針のまま)。テスト中・許可されない環境はキャッシュだけ。
語は data/ask/season_place.yaml の page・guide_page。"""
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from .park_page import esc, link, safe_url

URL_RE = re.compile(r"https?://[^\s<>\"、。，．（）「」『』【】〈〉《》]+")     # 2026-12-25: 全角の句読点・かっこで止まる(漢字の入った URL はそのまま)
_HIRA = re.compile(r"[ぁ-ゖー]+")
NL = chr(10)


def cfg():
    from . import season_place as SP
    return SP.cfg()["guide_page"]


def load_last(now, env=None):
    """直前のガイドの最終の文 {saved_at, brief, question, text}(有効期間は page.valid_hours)。なければ None。"""
    from . import answer_page as APG
    from . import guide_verify as GV
    try:
        doc = json.loads(GV.last_guide_path(env).read_text(encoding="utf-8"))
        saved = datetime.fromisoformat(doc["saved_at"])
    except (OSError, ValueError, KeyError):
        return None
    if not doc.get("text") or now < saved or now - saved > timedelta(hours=APG.cfg()["valid_hours"]):
        return None
    if doc.get("full_text"):                             # 段階85 第2部: ページは URL つきの出典の形から作る
        doc = {**doc, "chat_text": doc["text"], "text": doc["full_text"]}
    return doc


def newest(now, env=None):
    """ガイドの最終の文が、今までの形の直前の答え(ask/last_answer.json)・計画(ask/last_plan.json)より新しければ、その文。"""
    from . import answer_page as APG
    from . import ask
    g = load_last(now, env)
    if not g:
        return None
    others = [d.get("saved_at") for d in (APG.load_last(now, env), ask.load_last_plan(now, env)) if d and d.get("saved_at")]
    if any(datetime.fromisoformat(s) > datetime.fromisoformat(g["saved_at"]) for s in others):
        return None
    return g


def _body_text(text):
    """出典の節より前の本文(種の名前を探す範囲)。"""
    c = cfg()
    lines = []
    for ln in (text or "").splitlines():
        if ln.strip() in c["stop_headings"]:
            break
        lines.append(ln)
    return "\n".join(lines)


def _facts_candidates(bid, env=None):
    from . import guide_brief as GB
    p = GB.brief_dir(env) / f"{bid}.work" / "facts.json"
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [(sj, c) for sj, sub in (doc.get("subjects") or {}).items() for c in (sub or {}).get("candidates") or []]


def species(doc, env=None):
    """最終の文 → 写真に載せる種 [(和名, テーマ)](文に出た順。重複なし。最大 page.max_species)。"""
    from . import answer_page as APG
    return species_all(doc, env)[: APG.cfg()["max_species"]]


def species_all(doc, env=None):
    """最終の文 → 文に出る種 [(和名, テーマ)](文に出た順。重複なし。上限なし)。"""
    return [(n, th) for n, th, _w in _found(doc, env)]


def species_words(doc, env=None):
    """段階81 の続き 4: {和名: [文の中で見つけた語]}(写真を、その語が出る段落のそばに置くため)。"""
    out = {}
    for n, _th, w in _found(doc, env, all_hits=True):
        ws = out.setdefault(n, [n])
        if w and w not in ws:
            ws.append(w)
    return out


def _found(doc, env=None, all_hits=False):
    """→ [(和名, テーマ, 文の中の語)](文に出た順。all_hits が偽なら和名の重複なし)。"""
    from . import ask, guide_photos
    from . import species_alias as SA
    from . import answer_page as APG
    c = cfg()
    pp = ask.load_policy()["plan_page"]
    text = _body_text(doc.get("text"))
    found = []                                                        # (文の中の位置, 和名, テーマ)
    # 2026-12-12 続き(指示書 page-layout-followup §4。本人の決定): 文に名前の出る名所の記録の種(樹種・花の種類・公園の鳥)を
    # 足す経路(12/12 のコスモスが入った経路)と、樹種の分からない紅葉の答えに代表の木を足す経路はやめた。写真は文に名前の出る種だけ。
    table = guide_photos.load_table(env) if env else guide_photos.load_table()
    themes = _table_themes(env)
    reps = APG.cfg().get("representatives") or {}                     # 段階81 の追記: 総称の種(ツツジ・バラなど)も文から探す(写真は代表の種)
    words = {**{n: n for n in reps}, **{n: n for n in table}, **(c.get("aliases") or {}), **(pp.get("photo_aliases") or {})}
    rest = text
    for w in sorted(words, key=len, reverse=True):                    # 文に名前の出る種(長い語から。「河津桜」の中の「桜」は数えない)
        if len(w) < c["min_word_chars"] or w in (pp.get("skip_names") or []):
            continue
        for m in re.finditer(re.escape(w), rest):
            if not kata_ok(rest, m.start(), m.end(), w):              # species-reading §5: 「ライチョウ」の中の「イチョウ」は数えない
                continue
            if _HIRA.fullmatch(w) and not SA.short_ok(rest, m.start(), m.end()):   # followup §3: 2 字のひらがな(「ぶな」)は「並ぶなど」の中では数えない
                continue
            n = words[w]
            found.append((m.start(), n, themes.get(n) or c["alias_themes"].get(w), w))
        rest = rest.replace(w, "\0" * len(w))
    one = _one_char_words(env)                                        # 2026-12-12(指示書 page-layout-finish §2): 漢字 1 字の種名(場所の名前の中の字は数えない)
    if one:
        for pos, w in _one_char_hits(text, rest, one, _place_names_for(doc, env) | _item_names(text)):
            n, th = one[w]
            found.append((pos, n, themes.get(n) or th, w))
    try:                                                              # 段階82 の続き: 資料の季節の姿の写真(チングルマ(綿毛))は、答えに姿の語(綿毛)があれば載せる
        from . import guide_brief as GB
        fps = GB.load(doc.get("brief"), env).get("photos") or [] if doc.get("brief") else []
    except (OSError, ValueError, TypeError):
        fps = []
    have = {n for _p, n, _t, _w in found}
    for p in fps:
        pos = text.find(p["word"])
        if pos >= 0 and p["name"] not in have:
            found.append((pos, p["name"], themes.get(p["name"]) or c["alias_themes"].get(p["species"] + "の" + p["word"]), p["word"]))
    out, seen = [], set()
    drop = _yielded((n for _p, n, _t, _w in found), text)                     # 2026-12-12(species-reading §2): 具体的な桜の名前があれば「桜」の代表は出さない
    for _pos, n, th, w in sorted(found, key=lambda x: x[0]):
        if n and n not in drop and (all_hits or n not in seen) and n not in (pp.get("skip_names") or []):
            seen.add(n)
            out.append((n, th, w))
    return out


# ---- 指示書 weekend-page-sections 第2〜4部(2026-12-04): 総合ページ(紅葉・花・野鳥の見出しが 2 つ以上)の写真は項目ごと ----

def sec_cfg():
    return cfg()["sections"]


def heading_subject(heading, place_names=()):
    """見出しの文 → 対象(autumn_leaves など)か None(長い語から見る)。名所の名前(「本埜白鳥の郷」「紅葉台」)の中の語は数えない。"""
    hs = sec_cfg()["heading_subjects"]
    h = _mask(heading or "", place_names)
    for w in sorted(hs, key=len, reverse=True):
        if w in h:
            return hs[w]
    return None


def text_sections(text, place_names=()):
    """答えの文(出典の節より前)→ 項目の一覧 [{heading, subject, blocks: [塊の番号], text}](見出しの前の文は heading None)。
    塊の番号は answer_page.md_blocks(文全体)の番号。"""
    from . import answer_page as APG
    stops = set(cfg()["stop_headings"])
    out = [{"heading": None, "subject": None, "blocks": [], "text": ""}]
    for i, b in enumerate(APG.md_blocks(text or "")):
        if b["kind"] == "h2":
            if b["texts"][0] in stops:
                break
            out.append({"heading": b["texts"][0], "subject": heading_subject(b["texts"][0], place_names), "blocks": [], "text": ""})
            continue
        if b["kind"] == "h3" and b["texts"][0] in stops:
            break
        sec = out[-1]
        sec["blocks"].append(i)
        if b["kind"] != "h3":
            sec["text"] += APG._unbold("\n".join(b["texts"])) + "\n"
    return out


def is_sections_page(text, place_names=(), brief_subjects=None):
    """総合ページか: 対象の見出し(違う対象。名所の名前の中の語は数えない)が sections.min_subject_headings 以上で、
    資料の対象(brief_subjects。分かるとき)も同じ数以上。"""
    n = sec_cfg()["min_subject_headings"]
    if brief_subjects is not None and len(brief_subjects) < n:
        return False
    subs = {s["subject"] for s in text_sections(text, place_names) if s["subject"]}
    return len(subs) >= n


def _mask(text, names):
    """名所の名前(長い順)を同じ長さの記号で隠す(「もみじ回廊」の「もみじ」を種として数えない)。"""
    k = cfg()["min_word_chars"]                            # 設定は 1 回だけ読む(名前ごとに読むと、1 回のページで数秒遅くなった)
    for n in sorted({n for n in names if n and len(n) >= k and n in text}, key=len, reverse=True):
        text = text.replace(n, "\0" * len(n))
    return text


def _yielded(names, text=""):
    """本文に出た種の名前の集まり → 出さない総称の種の集まり(guide_page.generic_yield。具体的な種の名前があれば、総称の代表を重ねない)。
    写真の対応表に無い具体的な名前(「あたみ桜」)は、本文 text に generic_yield_re の形があるかで見る。"""
    names = set(names)
    c = cfg()
    out = {g for g, ys in (c.get("generic_yield") or {}).items() if g in names and names & set(ys or ())}
    return out | {g for g, rx in (c.get("generic_yield_re") or {}).items() if g in names and re.search(rx, text or "")}


def _one_char_words(env=None):
    """2026-12-12(指示書 page-layout-finish §2。本人の決定): 漢字 1 字の書き方 → (和名, テーマ)。
    書き方の表(guide_page.aliases・plan_page.photo_aliases)の 1 字の語のうち、当たる種が写真の対応表か総称の代表にあるものだけ。"""
    from . import ask, guide_photos
    from . import answer_page as APG
    c = cfg()
    oc = c.get("one_char") or {}
    pp = ask.load_policy()["plan_page"]
    table = guide_photos.load_table(env) if env else guide_photos.load_table()
    reps = APG.cfg().get("representatives") or {}
    themes = _table_themes(env)
    skip = set(pp.get("skip_names") or []) | set(guide_photos.photos_policy().get("skip_names") or [])
    rx = re.compile(oc.get("neighbor_block_re") or r"(?!)")
    out = {}
    for w, n in {**(pp.get("photo_aliases") or {}), **(c.get("aliases") or {})}.items():
        if not w or len(w) >= c["min_word_chars"] or not rx.fullmatch(w) or _HIRA.match(w):   # 漢字 1 字の語だけ
            continue
        if n in skip or w in skip or (n not in table and n not in reps):
            continue
        out[w] = (n, themes.get(n) or c["alias_themes"].get(w))
    return out


def _facility_names():
    """ビジターセンターの台帳の施設名と、情報源の台帳の発信元(括弧の前の名前も)。1 字の種名を隠す場所の名前に使う。"""
    from . import yamlcache
    from .paths import DATA_FILES_DIR
    out = set()
    try:
        for x in (yamlcache.load(DATA_FILES_DIR / "visitor_centers" / "centers.yaml") or {}).get("centers") or []:
            if isinstance(x, dict) and isinstance(x.get("name"), str):
                out |= {x["name"], re.split(r"[(（]", x["name"])[0].strip()}
    except (OSError, ValueError):
        pass
    for f in sorted((DATA_FILES_DIR / "sources").glob("*.yaml")):
        if f.name == "policy.yaml":
            continue
        try:
            doc = yamlcache.load(f) or {}
        except (OSError, ValueError):
            continue
        for x in doc.get("sources") or []:
            if isinstance(x, dict) and isinstance(x.get("publisher"), str):
                out |= {x["publisher"], re.split(r"[(（]", x["publisher"])[0].strip()}
    out.discard("")
    return out


def _item_names(text, known=()):
    """答えの場所の箇条の場所名(と括弧の前の名前)。"""
    out = set()
    for _i, _k, it in place_items(text, known):
        out |= {it["name"], re.split(r"[(（]", it["name"])[0].strip()}
    out.discard("")
    return out


def _place_names_for(doc, env=None):
    """1 字の種名を隠す場所の名前: 名所カタログ・観察の名所の名前、資料の候補(と別名・括弧の前の名前)、施設の名前。"""
    from . import ask
    from . import guide_brief as GB
    names = set(ask.place_names()) | _facility_names()
    for _sj, cand in _facts_candidates(doc.get("brief"), env):
        names |= {cand.get("name")} | set(cand.get("aliases") or [])
    try:
        brief = (GB.load(doc.get("brief"), env) or {}) if doc.get("brief") else {}
    except (OSError, ValueError, TypeError):
        brief = {}
    for x in brief.get("candidates") or []:
        if isinstance(x, dict) and x.get("name"):
            names |= {x["name"], re.split(r"[(（]", x["name"])[0]}
    names.discard(None)
    return names


def _one_char_hits(text, rest, one, names=()):
    """1 字の種名の当たり [(位置, 語)]。text は元の文(前後の字を見る)、rest は長い語を隠した同じ長さの文。
    場所の名前(names)の中の字・前後が漢字か隠した名前・語の字・one_char.exclude_re の形の中の字は数えない。"""
    if not one:
        return []
    oc = cfg().get("one_char") or {}
    nb = re.compile(oc.get("neighbor_block_re") or r"(?!)")
    ex = [(m.start(), m.end()) for p in oc.get("exclude_re") or [] for m in re.finditer(p, text)]
    masked = _mask(rest, names)

    def blocked(a, b):                                           # 前後が漢字か隠した名前・語、または除く形の中
        prev = text[a - 1] if a > 0 else ""
        nxt = text[b] if b < len(text) else ""
        return any(x and (x == "\0" or nb.fullmatch(x)) for x in (prev, nxt)) or any(s <= a < e for s, e in ex)

    ok = set()                                                   # species-reading §4: 読んでよい熟語(紅梅・藤棚)の中の字。熟語の外側の前後は同じ決まりで見る
    for w in _compounds():
        for m in re.finditer(re.escape(w), masked):
            if not blocked(m.start(), m.end()):
                ok |= {m.start() + k for k, c in enumerate(w) if c in one}
    out = []
    for i, ch in enumerate(masked):
        if ch not in one:
            continue
        if i not in ok and blocked(i, i + 1):                   # 隠した名前・語に続く字も読まない
            continue
        if not group_ok(text, i + 1, ch):                       # shirohara-family §2: 「梅の仲間」の梅は読まない
            continue
        out.append((i, ch))
    return out


def _compounds():
    """前後が漢字でも 1 字の種名を読んでよい熟語(guide_page.one_char.compounds_file。# の行は説明)。"""
    f = (cfg().get("one_char") or {}).get("compounds_file")
    if not f:
        return []
    from . import paths
    p = paths.DATA_FILES_DIR / "ask" / f
    return [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def _word_table(cands, env=None):
    """文の中で探す語 → (和名, テーマ)。写真の対応表・別名・総称の代表・種の名前の表と、資料の候補の種(今年の現況の種・樹種・花の種類・公園の鳥)。"""
    from . import ask, guide_photos
    from . import answer_page as APG
    from . import species_alias as SA
    c = cfg()
    pp = ask.load_policy()["plan_page"]
    table = guide_photos.load_table(env) if env else guide_photos.load_table()
    themes = _table_themes(env)
    alias = {**(pp.get("photo_aliases") or {}), **(c.get("aliases") or {})}
    out = {}
    skip = set(pp.get("skip_names") or []) | set(guide_photos.photos_policy().get("skip_names") or [])   # 「カモ」「シギ」など種を決めない語

    def put(w, n, th=None):
        if not w or not n or len(w) < c["min_word_chars"] or w in skip or n in skip:
            return
        out.setdefault(w, (n, th or themes.get(n) or c["alias_themes"].get(w)))
    for sj, cand in cands:
        th = c["subject_themes"].get(sj)
        cur = cand.get("current") or {}
        raw = [cur.get("kind")] + list(cand.get("flower_kinds") or []) + list(cand.get("tree_species") or []) + [b.get("name") for b in cand.get("park_birds") or []]
        for w in raw:
            if w:
                put(w, alias.get(w, w), th)
    for n in table:
        put(n, n)
    for n in (APG.cfg().get("representatives") or {}):
        put(n, n)
    for n in SA.canonical_names():
        put(n, n)
    for w, n in alias.items():
        put(w, n)
    for w, n in SA.table_hiragana().items():
        put(w, n)
    return out


def section_plan(doc, env=None):
    """総合ページの写真の割り当て。総合ページでなければ None。
    → {"sections": [{heading, subject, blocks, species: [{name, theme, words, derived}], center}], "names": [和名(載せる順)],
       "named": [本文に名前の出る種], "words": {和名: [語]}, "derived": {和名: 場所 か "fallback"}}"""
    from . import ask
    from . import species_alias as SA
    c = cfg()
    text = doc.get("text") or ""
    cands = _facts_candidates(doc.get("brief"), env)
    place_names = {cand.get("name") for _sj, cand in cands} | set(ask.place_names())
    for _sj, cand in cands:
        place_names |= set(cand.get("aliases") or [])
    try:
        from . import guide_brief as GB
        bsubs = (GB.load(doc.get("brief"), env) or {}).get("subjects") if doc.get("brief") else None
    except (OSError, ValueError, TypeError):
        bsubs = None
    if not is_sections_page(text, place_names, bsubs):
        return None
    words = _word_table(cands, env)
    one = _one_char_words(env)                                   # 2026-12-12(指示書 page-layout-finish §2): 漢字 1 字の種名
    one_names = (place_names | _facility_names() | _item_names(text, place_names)) if one else set()
    drop = _yielded((h["name"] for h in _hits_in_order(_body_text(text), words, one, one_names)), _body_text(text))   # species-reading §2(場所の名前の「河津桜」も具体的な桜の名前として数える)
    secs, seen, all_words = [], set(), {}
    for s in text_sections(text, place_names):
        if s["heading"] is None:
            continue
        masked = _mask(s["text"], place_names)
        hits, rest = {}, masked
        for w in sorted(words, key=len, reverse=True):                 # 長い語から(「河津桜」の中の「桜」は数えない)
            for m in re.finditer(re.escape(w), rest):
                if _HIRA.fullmatch(w) and not SA.short_ok(rest, m.start(), m.end()):   # 「しばらく」の中の「ばら」は数えない
                    continue
                if not kata_ok(rest, m.start(), m.end(), w):            # species-reading §5: 「ライチョウ」の中の「イチョウ」は数えない
                    continue
                n, th = words[w]
                h = hits.setdefault(n, {"name": n, "theme": th, "count": 0, "pos": m.start(), "words": []})
                h["count"] += 1
                h["pos"] = min(h["pos"], m.start())
                if w not in h["words"]:
                    h["words"].append(w)
            rest = rest.replace(w, "\0" * len(w))
        for pos, w in _one_char_hits(masked, rest, one, one_names):
            n, th = one[w]
            h = hits.setdefault(n, {"name": n, "theme": th, "count": 0, "pos": pos, "words": []})
            h["count"] += 1
            h["pos"] = min(h["pos"], pos)
            if w not in h["words"]:
                h["words"].append(w)
        named = sorted((h for h in hits.values() if h["name"] not in drop), key=lambda h: (-h["count"], h["pos"]))
        center = named[0]["name"] if named else None
        sp = []
        for h in named:
            if h["name"] in seen:
                continue
            seen.add(h["name"])
            sp.append({"name": h["name"], "theme": h["theme"] or c["subject_themes"].get(s["subject"]), "words": h["words"], "derived": None})
            all_words.setdefault(h["name"], []).extend(w for w in h["words"] if w not in all_words.get(h["name"], []))
        # 2026-12-12 続き(指示書 page-layout-followup §3。本人の決定): 種の名前が 1 つも無い項目に、名所の記録の種・代表の木を
        # 「本文に種の名前は出ていません」と添えて足す形(2026-12-04)はやめた。本文に出ない種には写真を付けない。
        secs.append({**s, "species": sp, "center": center})
    names = [x["name"] for s in secs for x in s["species"]]
    return {"sections": secs, "names": names, "named": list(names),
            "words": {n: all_words.get(n) or [n] for n in names}, "derived": {}}


# ---- 指示書 page-layout-20261212(本人の決定 2026-12-12): 場所ごとのブロック(場所名・補足・状況の文・その場所の写真) ----

def place_cfg():
    return cfg()["places"]


def _limit(v):
    return v["value"] if isinstance(v, dict) else v


def place_items(text, known=()):
    """答えの文(出典などの見出しより前)の「- **場所名**(補足) — 状況の文」の箇条 → [(塊の番号, 箇条の番号, {name, meta, body})]。
    名前が名所の名前(known)にあるか、補足(括弧)のある箇条だけを場所とみなす(「**注意**: …」のような箇条を場所にしない)。"""
    from . import answer_page as APG
    stops = set(cfg()["stop_headings"])
    rx = re.compile(place_cfg()["item_re"])
    out = []
    for i, b in enumerate(APG.md_blocks(text or "")):
        if b["kind"] in ("h2", "h3") and b["texts"][0] in stops:
            break
        if b["kind"] != "ul":
            continue
        for k, t in enumerate(b["texts"]):
            m = rx.match(t.strip())
            if not m:
                continue
            name, meta = m.group(1).strip(), (m.group(2) or "").strip() or None
            base = re.split(r"[(（]", name)[0].strip()
            if meta is None and name not in known and base not in known:
                continue
            out.append((i, k, {"name": name, "meta": meta, "body": m.group(3).strip()}))
    return out


_KATA_CH = re.compile(r"[ァ-ヶー]")
_KATA_WORD = re.compile(r"[ァ-ヶー]+")


def kata_ok(text, a, b, w=None):
    """文 text の a〜b の語(w。省くと text[a:b])を種の名前として読んでよいか(指示書 species-reading §5。すべての経路で使う)。
    カタカナだけの語の前後がカタカナなら、長いカタカナの語の一部なので読まない(「ライチョウ」の中の「イチョウ」、「ヒナリンドウ」の中の「リンドウ」)。
    種の名前のあとに「類」「科」「属」「の仲間」が続くときも読まない(group_ok。guide_page.generic_group_block)。"""
    w = text[a:b] if w is None else w
    if not group_ok(text, b, w):
        return False
    if not _KATA_WORD.fullmatch(w or ""):
        return True
    return not any(x and _KATA_CH.fullmatch(x) for x in (text[a - 1:a] if a > 0 else "", text[b:b + 1]))


def group_ok(text, b, w=None):
    """文 text の位置 b で終わる種の名前 w を、種として読んでよいか(指示書 shirohara-family §2。すべての経路で使う)。
    あとに「類」「科」「属」「の仲間」が続くとき(「ツツジ科の植物」「カモ類」「サクラ類」)は仲間の総称なので読まない
    (guide_page.generic_group_block。words があればその語だけ)。"""
    g = cfg().get("generic_group_block") or {}
    if g.get("words") and w not in g["words"]:
        return True
    return not re.match(g.get("next_re") or r"(?!)", text[b:])


def kata_in(w, text):
    """語 w が文 text に、読んでよい形(kata_ok)で 1 回でも出るか(公開の前の確かめの「本文に名前が出るか」)。"""
    return any(kata_ok(text, m.start(), m.end(), w) for m in re.finditer(re.escape(w), text or "")) if w else False


def _hits_in_order(text, words, one=None, names=()):
    """文の中の種の語 → [{name, theme, pos, words}](文に出た順。長い語から探す。「しばらく」の中の「ばら」は数えない)。
    one(1 字の種名。_one_char_words)を渡すと、長い語のあとに 1 字の種名も数える(names の場所の名前の中の字は数えない)。
    カタカナの語が前後のカタカナに続くとき(「ライチョウ」の中の「イチョウ」)は数えない(kata_ok。species-reading §5 からすべての経路)。"""
    from . import species_alias as SA
    hits, rest = {}, text

    def add(n, th, pos, w):
        h = hits.setdefault(n, {"name": n, "theme": th, "pos": pos, "words": []})
        h["pos"] = min(h["pos"], pos)
        if w not in h["words"]:
            h["words"].append(w)
    for w in sorted(words, key=len, reverse=True):
        for m in re.finditer(re.escape(w), rest):
            if _HIRA.fullmatch(w) and not SA.short_ok(rest, m.start(), m.end()):
                continue
            if not kata_ok(rest, m.start(), m.end(), w):
                continue
            n, th = words[w]
            add(n, th, m.start(), w)
        rest = rest.replace(w, "\0" * len(w))
    for pos, w in _one_char_hits(text, rest, one, names):
        n, th = one[w]
        add(n, th, pos, w)
    return sorted(hits.values(), key=lambda h: h["pos"])


def _norm_heading(t):
    """見出しの比べる形(括弧の日付・日付の語・「の」・空白を除く)。「今週のおすすめ(12/12・12/13)」と「今週末のおすすめ」は同じ「おすすめ」。"""
    t = re.sub(r"[(（][^)）]*[)）]", "", t or "")
    dw = list(cfg()["dated_title"]["words"]) + list(cfg()["title"]["date_words"])
    for w in sorted(set(dw), key=len, reverse=True):
        t = t.replace(w, "")
    return re.sub(r"[\sの]", "", t)


def place_plan(doc, env=None, title=None, sections=None, has_photo=None):
    """場所ごとのブロックの写真の割り当て。本文に場所の箇条が無いか、どの場所にも種が出なければ None(今までの形)。
    写真は、その場所の状況の文に名前の出る種(文の順)。文に 1 つも無ければ、場所の名前に出る種(「本埜白鳥の郷」の白鳥)。
    名所の記録の種(花の種類・公園の鳥など)・代表の木は足さない(本文に出ない種の写真を載せない)。同じ種は最初の場所だけ。
    確かめられていない場所(資料の unread_sources の対象に名前が出る場所)の種は載せない。
    sections(総合ページの section_plan の結果。指示書 page-layout-followup §3)を渡すと、総合ページの場所ごとのブロック:
    紅葉・花・野鳥の見出しはそのまま残し、その下に場所のブロックを並べる。同じ場所が 2 つの見出しに出るときは、最初の見出しの
    ブロックだけにし、後の文と写真もそこにまとめる(dup_of)。対象の見出しの項目で、場所の文の外(場所でない箇条・段落)にだけ
    名前の出る種は、その項目の最後に写真を置く(extra。今までの総合ページと同じ場所)。項目の中心の種は centers。
    has_photo(場所の名前) → 場所の代表写真があるか(2026-12-17)。あれば、種の名前が 1 つも出ない答えも場所ごとのブロックにする。
    → {"items": {"塊:箇条": {name, meta, body, species: [{name, theme, words, from}], unread, dup_of}}, "rename": {塊: 見出し},
       "into": {段落の塊: "塊:箇条"}, "aside": [段落の塊], "names": [和名], "named": [和名], "words": {和名: [語]}, "unread": [場所],
       "extra": {見出しの塊: [{name, theme, words}]}, "centers": {見出しの塊: 和名}, "sections": 総合ページか}"""
    from . import ask
    from . import guide_brief as GB
    from . import answer_page as APG
    text = doc.get("text") or ""
    cands = _facts_candidates(doc.get("brief"), env)
    try:
        brief = (GB.load(doc.get("brief"), env) or {}) if doc.get("brief") else {}
    except (OSError, ValueError, TypeError):
        brief = {}
    place_names = {cand.get("name") for _sj, cand in cands} | set(ask.place_names())
    for _sj, cand in cands:
        place_names |= set(cand.get("aliases") or [])
    for x in brief.get("candidates") or []:
        if isinstance(x, dict) and x.get("name"):
            place_names |= {x["name"], re.split(r"[(（]", x["name"])[0]}
    place_names.discard(None)
    found = place_items(text, place_names)
    if not found:
        return None
    words = _word_table(cands, env)
    one = _one_char_words(env)                                   # 2026-12-12(指示書 page-layout-finish §2): 漢字 1 字の種名(場所の文だけ。場所の名前からは拾わない)
    one_names = (place_names | _facility_names() | _item_names(text, place_names)) if one else set()
    targets = [str(x.get("target") or "") for x in ((brief.get("unread_sources") or {}).get("items") or []) if isinstance(x, dict)]
    drop = _yielded((h["name"] for h in _hits_in_order(_body_text(text), words, one, one_names)), _body_text(text))   # species-reading §2(場所の名前の「河津桜」も具体的な桜の名前として数える)
    items, seen, all_words, unread_places = {}, set(), {}, []
    first_of, blocked = {}, set()                                # 総合ページ: 場所の名前(括弧の前)→ 最初のブロック
    for i, k, it in found:
        name = it["name"]
        base = re.split(r"[(（]", name)[0].strip()
        unread = any(n and n in t for t in targets for n in (name, base))
        dup = first_of.get(base) if sections is not None else None
        if sections is not None:
            first_of.setdefault(base, f"{i}:{k}")
        sp, again, hit_order = [], [], []                                       # again: ほかの場所のブロックに写真を載せた種(場所の写真があるブロックのアイコンだけに使う)
        if unread:
            unread_places.append(name)
            if True:                                             # 確かめられていない場所の文の種を、節の最後の写真にも回さない(総合ページ・それ以外とも)
                blocked |= {h["name"] for h in _hits_in_order(_mask(it["body"], place_names | {name, base}), words, one, one_names)}
        else:
            hits, src = _hits_in_order(_mask(it["body"], place_names | {name, base}), words, one, one_names), "body"
            if not hits:
                hits, src = _hits_in_order(name, words), "name"
            if dup and src == "name":                            # 2 回目の場所: 名前から拾う種は最初のブロックで拾っている
                hits = []
            hits = [h for h in hits if h["name"] not in drop]
            hit_order = [h["name"] for h in hits]
            for h in hits:
                if h["name"] in seen:
                    if not dup and h["name"] not in [x["name"] for x in again + sp]:
                        again.append({"name": h["name"]})
                    continue
                seen.add(h["name"])
                sp.append({"name": h["name"], "theme": h["theme"], "words": h["words"], "from": src})
                all_words.setdefault(h["name"], []).extend(w for w in h["words"] if w not in all_words.get(h["name"], []))
        if dup:                                                  # 写真は最初のブロックにまとめる(同じ場所を 2 回出さない)
            items[dup]["species"] += sp
            sp = []
        items[f"{i}:{k}"] = {**it, "species": sp, "unread": unread, "dup_of": dup, **({"again": again, "hit_order": hit_order} if again else {})}
    scenes = has_photo is not None and any(has_photo(it["name"]) for it in items.values())
    blocks = APG.md_blocks(text)
    stops = set(cfg()["stop_headings"])
    rename, into, aside = {}, {}, []
    by_block = {}
    for key, it in items.items():
        by_block.setdefault(int(key.split(":")[0]), []).append((key, it))
    for key, it in items.items():                                 # 2 回目の場所の後ろの段落も、最初のブロックへ
        if it.get("dup_of"):
            it["_to"] = it["dup_of"]
    sec_places = []
    want = _norm_heading(title) if title else None
    for i, b in enumerate(blocks):
        if b["kind"] in ("h2", "h3") and b["texts"][0] in stops:
            break
        if b["kind"] == "h2":
            sec_places = []
            if want and _norm_heading(b["texts"][0]) == want:
                rename[i] = place_cfg()["same_heading"]
            continue
        if i in by_block:
            sec_places += by_block[i]
            continue
        if b["kind"] == "p" and sec_places:                      # 場所の箇条のあとの段落(知識のひとことなど)
            t = APG._unbold(b["texts"][0])
            rel = [it.get("_to") or key for key, it in sec_places if it["name"] in t or re.split(r"[(（]", it["name"])[0] in t]
            if len(set(rel)) == 1:
                into[i] = rel[0]
            else:
                aside.append(i)
    for it in items.values():
        it.pop("_to", None)
    extra, centers = {}, {}
    if sections is not None:                                     # 総合ページ: 項目の中で、場所の文の外にだけ名前の出る種(本文に出る種)
        heads = [i for i, b in enumerate(blocks) if b["kind"] == "h2"]
        by_heading = {}
        for s in sections["sections"]:
            if s.get("heading") is None:
                continue
            h = next((i for i in heads if blocks[i]["texts"][0] == s["heading"] and i not in by_heading), None)
            if h is None:
                continue
            by_heading[h] = s
            if s.get("center"):
                centers[h] = s["center"]
            if not s.get("subject"):
                continue
            for x in s["species"]:
                if x["name"] in seen or x["name"] in blocked:
                    continue
                seen.add(x["name"])
                extra.setdefault(h, []).append({"name": x["name"], "theme": x["theme"], "words": x["words"]})
                all_words.setdefault(x["name"], []).extend(w for w in x["words"] if w not in all_words.get(x["name"], []))
    if sections is None:                                         # 2026-12-12(指示書 page-layout-outside-species。本人の決定): 総合ページでないページも、
        if not scenes and not any(it["species"] for it in items.values()):      # どの場所の文・名前にも種が出ない答えは、今までどおり今までの形(下の判定と同じ)
            return None
        _outside_species(blocks, stops, items, place_names | one_names | {re.split(r"[(（]", it["name"])[0].strip() for it in items.values()}
                         | {it["name"] for it in items.values()}, words, one, one_names, targets, seen, blocked | drop, extra, all_words)
    names = [x["name"] for it in items.values() for x in it["species"]] + [x["name"] for xs in extra.values() for x in xs]
    if not names and not scenes:                                 # どの場所の文・名前にも種が出ない答え(導入文だけに「梅」など): 今までの形(写真が 0 枚にならないように)
        return None
    return {"items": items, "rename": rename, "into": into, "aside": aside, "names": names, "named": list(names),
            "words": {n: all_words.get(n) or [n] for n in names}, "unread": unread_places,
            "extra": extra, "centers": centers, "sections": sections is not None}


def _outside_species(blocks, stops, items, mask_names, words, one, one_names, targets, seen, blocked, extra, all_words):
    """総合ページでない場所ごとのページ: 場所の文の外(導入文・知識のひとこと・節の説明の文・場所でない箇条)にだけ名前の出る種を、
    その種の名前が出た節(h2 の見出しから次の見出しまで)の最後の写真にする(extra。総合ページの項目の最後と同じ部品)。
    導入文(最初の見出しより前)にだけ出る種は、最初の節の最後(見出しが無ければページの最後 = extra[-1])。
    場所のブロックに出た種(seen)・確かめられていない場所の文の種と、読めなかった情報源の対象の文に出る種(blocked)は載せない。
    カタカナの語は、もっと長いカタカナの語の一部なら数えない(手元の答えで「ライチョウ」からイチョウを拾ったため)。"""
    texts, h, order = {}, None, []
    unread_lines = {(int(k.split(":")[0]), int(k.split(":")[1])) for k, it in items.items() if it.get("unread")}
    for i, b in enumerate(blocks):
        if b["kind"] in ("h2", "h3") and b["texts"][0] in stops:
            break
        if b["kind"] == "h2":
            h = i
            order.append(h)
            continue
        if b["kind"] == "h3":
            continue
        lines = [t for k, t in enumerate(b["texts"]) if (i, k) not in unread_lines]
        texts[h] = texts.get(h, "") + "\n".join(lines) + "\n"
    blocked = set(blocked)
    for t in targets:                                            # 「注意」の読めなかった情報源の文(「桜山公園の冬桜の開花状況」)の種は載せない
        blocked |= {x["name"] for x in _hits_in_order(_mask(t, mask_names), words, one, one_names)}
    first = order[0] if order else -1
    plan = [(h, texts.get(h, "")) for h in order] + [(None, texts.get(None, ""))]   # 節を先に、導入文は最後(節に出る種はその節へ)
    for h, t in plan:
        for x in _hits_in_order(_mask(t, mask_names), words, one, one_names):   # 「ライチョウ」の中の「イチョウ」を数えない(kata_ok)
            if x["name"] in seen or x["name"] in blocked:
                continue
            seen.add(x["name"])
            extra.setdefault(first if h is None else h, []).append({"name": x["name"], "theme": x["theme"], "words": x["words"]})
            all_words.setdefault(x["name"], []).extend(w for w in x["words"] if w not in all_words.get(x["name"], []))


def page_title(doc, env=None):
    """ページの題(<title>・<h1>・Artifact の題)。title_for の題に、相対の日付の語(今週末・今日など)があり、資料の期間が 1 つなら日付を付ける
    (「今週のおすすめ(12/12・12/13)」)。指示書 page-layout-20261212 §3-1。"""
    from . import guide_brief as GB
    t, origin = _title(doc, env, origin_head=False)
    D = cfg()["dated_title"]
    head = [cfg()["title"]["origin_fmt"].format(origin=origin)] if origin else []   # 2026-12-15(本人の決定): 出発地は括弧の中の先頭(「今週末のおすすめ(横浜から・12/19・12/20)」)
    if not any(w in t for w in D["words"]):
        return D["fmt"].format(title=t, dates=D["sep"].join(head)) if head else t
    try:
        brief = (GB.load(doc.get("brief"), env) or {}) if doc.get("brief") else {}
    except (OSError, ValueError, TypeError):
        brief = {}
    periods = ((brief.get("dates") or {}).get("periods")) or []
    days = []
    if len(periods) == 1 and periods[0]:
        from datetime import date as _date
        try:
            days = [_date.fromisoformat(x) for x in dict.fromkeys(periods[0])]
        except (TypeError, ValueError):
            days = []
    parts = head + [D["date_fmt"].format(m=d.month, d=d.day) for d in days]
    return D["fmt"].format(title=t, dates=D["sep"].join(parts)) if parts else t


def split_knowledge_sources(text, cited_cards):
    """第4部: 出典の節のうち、知識カード(cited_cards の URL)の行を「知識の出典」の節に分ける(行は変えない)。"""
    if not cited_cards:
        return text
    lines = (text or "").split("\n")
    stops = set(cfg()["stop_headings"])
    try:
        i0 = next(i for i, ln in enumerate(lines) if ln.strip() in stops)
    except StopIteration:
        return text
    head, src = lines[: i0 + 1], lines[i0 + 1:]
    keep, know = [], []
    for ln in src:
        m = URL_RE.search(ln)
        (know if m and m.group(0)[:url_end(m.group(0))] in cited_cards else keep).append(ln)
    if not know:
        return text
    while keep and not keep[-1].strip():
        keep.pop()
    return "\n".join(head + keep + ["", "## " + sec_cfg()["knowledge_heading"]] + know)


def _table_themes(env=None):
    """{和名: テーマ}(どの対応表にあるか)。"""
    from . import guide, guide_photos
    ph = guide_photos.photos_policy()
    out = {}
    for theme, t in (ph.get("themes") or {}).items():
        f = t.get("table_file")
        if not f:
            continue
        for path in (guide.GUIDE_DIR / f, guide_photos.export_dir(env) / f):
            for r in guide_photos._read_table(path):
                out.setdefault(r["name"], theme)
    return out


def ensure_photos(names_themes, env=None, http_get=None, http_bytes=None):
    """キャッシュにない種の写真を、テーマごとに確認なしで補う(承認B)。許可されない環境は取りに行かない。→ {ran, requests, results}"""
    from . import guide, guide_photos
    policy = guide.load_policy()
    hg, hb, closer = guide_photos._ensure_http(policy, http_get, http_bytes)
    if hg is None:
        return {"ran": False, "reason": closer, "requests": 0, "results": {}}
    total = {"ran": True, "requests": 0, "results": {}}
    try:
        by = {}
        for n, th in names_themes:
            by.setdefault(th or cfg()["default_theme"], []).append(n)
        left = policy["photos"]["max_requests_per_run"]["value"]
        for th, ns in by.items():
            if left <= 0:
                break
            r = guide_photos.ensure(ns, theme=th, policy=policy, http_get=hg, http_bytes=hb, phenology=True, max_requests=left, env=env)
            total["requests"] += r["requests"]
            left -= r["requests"]
            total["results"].update(r["results"])
            if r["status"] != "ok":
                break
    finally:
        if closer is not None and hasattr(closer, "close"):
            closer.close()
    if total["requests"]:
        guide_photos._log_requests(total["requests"], "guide_answer_page")
    return total


def without_page_offer(text):
    """「写真つきのページにもできます。」の行を外す(もうページなので。今までの形の答えだけに付く)。"""
    from . import offers as OF
    drop = {o["text"] for o in OF.load()["offers"] if o["id"] == "photo_page"}
    return "\n".join(ln for ln in (text or "").split("\n") if ln.strip() not in drop)


def clean_text(text):
    """太字の印(**)だけ外す(文は変えない)。"""
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text or "")


def not_yet_species(doc, env=None):
    """2026-12-11: 咲く前の場所だけに出る花の種(写真は咲いた姿なので、説明に guide_page.not_yet.note を足す)。
    資料の花の名所のうち、本文(出典より前)に名前の出る場所を見て、現況の状態が not_yet.states の場所にだけ出る種。
    同じ種が咲いている(または現況の分からない)場所にも出るなら足さない。"""
    from . import ask
    from .plan_page import species_of
    ny = cfg().get("not_yet") or {}
    states = set(ny.get("states") or ())
    text = _body_text(doc.get("text"))
    pp = ask.load_policy()["plan_page"]
    yet, other = set(), set()
    for sj, cand in _facts_candidates(doc.get("brief"), env):
        if sj not in (ny.get("subjects") or ()) or not any(n and n in text for n in [cand.get("name")] + list(cand.get("aliases") or [])):
            continue
        st = (cand.get("current") or {}).get("state")
        for n in species_of(cand, sj, pp):
            (yet if st in states else other).add(n)
    return yet - other


def not_yet_places(bid, text, env=None):
    """2026-12-11(照合の警告): 本文(出典より前)に名前の出る花の名所のうち、現況の状態が not_yet.states の場所。
    判定は not_yet_species と同じ(写真に「写真は咲いたときの姿です。」を付ける条件。新しい語は作らない)。
    → [{name, state(現況の語。資料の元の言い方), names(本文に出た名前・別名)}]"""
    ny = cfg().get("not_yet") or {}
    states = set(ny.get("states") or ())
    body = _body_text(text)
    out = []
    for sj, cand in _facts_candidates(bid, env):
        names = [n for n in [cand.get("name")] + list(cand.get("aliases") or []) if n and n in body]
        if sj not in (ny.get("subjects") or ()) or not names:
            continue
        cur = cand.get("current") or {}
        if cur.get("state") in states:
            out.append({"name": cand.get("name"), "state": cur.get("state_raw") or cur.get("state"), "names": names})
    return out


def place_photo_getter(doc, env=None, candidates=False, net=None):
    """場所の代表写真(2026-12-17)→ 場所の名前から (メタ, バイト列) か None を返す関数。資料の候補の place_id があればそれで、なければ名前で引く。
    読む順番はリポジトリ → キャッシュ → 通信(net を渡したときだけ。承認した写真だけ)。読めない写真は「なし」(今までの形のまま)。"""
    from . import guide_brief as GB
    from . import place_photos as PP
    try:
        brief = (GB.load(doc.get("brief"), env) or {}) if doc.get("brief") else {}
    except (OSError, ValueError, TypeError):
        brief = {}
    ids = {x["name"]: x.get("place_id") for x in brief.get("candidates") or [] if isinstance(x, dict) and x.get("name")}
    known = {}

    def get(name):
        if name not in known:
            r = PP.find_row(ids.get(name), name, candidates=candidates)
            known[name] = PP.place_image(r, env, fetch=net) if r else None
        return known[name]
    return get


# ---- [仮] 2026-12-25(指示書 1-3): 今までの形の答えのページ ----

def is_simple(doc):
    return bool((doc or {}).get("simple")) and bool((cfg().get("simple") or {}).get("enabled"))


def with_simple_note(text):
    """結論(最初の行)のすぐ下に「今回は簡易版です。…」を置く。"""
    lines = (text or "").split("\n")
    i = next((k for k, ln in enumerate(lines) if ln.strip()), None)
    if i is None:
        return text
    return "\n".join(lines[: i + 1] + ["", cfg()["simple"]["note"], ""] + lines[i + 1:])


def simple_radar(doc, env=None):
    """答えの文に出ている場所だけのイキモノレーダー → (HTML, CSS, 数字の出どころ) か None(資料に段・座標が無い・場所が無い)。"""
    from . import guide_brief as GB
    from . import origins as OR
    from . import page_tiers as PT
    from . import radar as RD
    try:
        brief = (GB.load(doc.get("brief"), env) or {}) if doc.get("brief") else {}
    except (OSError, ValueError, TypeError):
        return None
    body = _body_text(doc.get("text"))
    names = list(dict.fromkeys(r["name"] for r in brief.get("candidates") or [] if r.get("name") and r["name"] in body))
    got = PT.page_plan(brief, body, names)
    if not got or not got["upper"]:
        return None
    pts = [dict(u, species="") for u in got["upper"] if u.get("lat") is not None]
    origin = OR.lookup(got["origin"]) if got.get("origin") else None
    html_text, _missing = RD.build(pts, origin)
    return (html_text, RD.CSS, PT.radar_sources(brief)) if html_text else None


def add_simple_radar(html_text, doc, env=None):
    """ページの「簡易版」の段落のすぐ後ろにレーダーを入れる → (HTML, 数字の出どころ か None, 標準エラーの行の一覧)。数字の確かめに通らなければ入れない。"""
    from . import radar as RD
    got = simple_radar(doc, env)
    if got is None:
        return html_text, None, []
    rhtml, css, src = got
    if RD.check(rhtml, src):
        return html_text, None, [cfg()["simple"]["radar_dropped"]]
    at = html_text.find("</p>", html_text.find(esc(cfg()["simple"]["note"])))
    if at < 0:
        return html_text, None, []
    at += len("</p>")
    out = html_text[:at] + "\n" + rhtml + html_text[at:]
    return out.replace("</style>", css + "</style>", 1), src, []


def make(doc, now, env=None, fetch=True, http_get=None, http_bytes=None, candidates=False):
    """直前のガイドの答えのページを作ってデータ置き場に書く。→ {path, line, species, photos, fetched}
    candidates=True(見本だけ): 承認していない場所の写真も印つきで載せる。別の名前のファイルに書き、公開するページの記録は変えない。"""
    from . import place_photos as PP
    from . import answer_page as APG
    from . import ask, guide, guide_page, guide_photos, plan_page
    plan = section_plan(doc, env)                                # 指示書 weekend-page-sections 第2部: 総合ページは項目ごと(None なら今までどおり)
    title = page_title(doc, env)                                  # 指示書 page-layout-20261212 §3-1: 日付つきの題(<title>・<h1>・Artifact の題)
    scene_of = place_photo_getter(doc, env, candidates, PP.page_fetcher(env) if fetch else None)
    pplan = place_plan(doc, env, title, sections=plan, has_photo=scene_of)          # §3-3: 場所の箇条がある答えは場所ごとのブロック(総合ページも。指示書 page-layout-followup §3)
    if pplan is not None:
        sp_all = [(x["name"], x["theme"]) for it in pplan["items"].values() for x in it["species"]] + \
                 [(x["name"], x["theme"]) for xs in (pplan.get("extra") or {}).values() for x in xs]
    elif plan is not None:
        th = {x["name"]: x["theme"] for s in plan["sections"] for x in s["species"]}
        sp_all = [(n, th.get(n)) for n in plan["names"]]
    else:
        sp_all = species_all(doc, env)
    sp = sp_all if pplan is not None else sp_all[: APG.cfg()["max_species"]]   # 場所ごとのブロックの上限は場所ごとに数える(places.max_per_place・max_total)
    table0 = guide_photos.load_table(env) if env else guide_photos.load_table()
    tiers = _tier_plan(doc, pplan, env) if pplan is not None else None   # 2026-12-19 指示書 page-unify 2-2: 上の段(答えの文)と下の段(例年の見頃)
    if tiers:
        from . import page_tiers as PT
        sp = sp + [(n, PT.PHOTO_THEME.get(row["subject"])) for row in tiers["lower"] for n in row["species"]]   # 写真のテーマは日本語の名前(guide_photos の themes)
    want = [((APG.representative(n) or {}).get("name") if n not in table0 and APG.representative(n) else n, th) for n, th in sp]   # 総称の種は代表の種の写真を補う
    fetched = ensure_photos(want, env, http_get, http_bytes) if fetch and sp else {"ran": False, "requests": 0, "results": {}}
    pol = guide.load_policy()
    gp = pol["photos"]
    pp = ask.load_policy()["plan_page"]
    table = guide_photos.load_table(env) if env else guide_photos.load_table()

    not_yet = not_yet_species(doc, env)                           # 2026-12-11: 咲く前の場所の花には「写真は咲いたときの姿です」
    not_yet |= {APG.representative(n)["name"] for n in not_yet if APG.representative(n)}

    def photo_for(name):
        row = table.get(name)
        if not row:
            return None
        got = guide_photos.load_photo(row["taxon_id"], env) if env else guide_photos.load_photo(row["taxon_id"])
        if got and name in not_yet:
            got = ({**got[0], "_not_yet": True}, got[1])
        return got

    def credit(meta):
        line = plan_page.author_credit(meta, gp)                 # 状態(開花など)は出さない(段階81 の追記)
        return cfg()["not_yet"]["note"] + line if meta.get("_not_yet") else line
    scenes = {key: scene_of(it["name"]) for key, it in pplan["items"].items() if not it.get("dup_of") and scene_of(it["name"])} if pplan is not None else {}
    if tiers:
        for row in tiers["lower"]:
            row["scene"] = scene_of(row["name"])
        _add_radar(tiers, pplan)                                  # 2-3: イキモノレーダー(上の段・下の段と同じ場所・同じ値)

    def icon_for(name, got):
        row = table.get(name)
        icon = PP.species_icon(row["taxon_id"], env) if row else None
        return ({**got[0], "image_type": icon[0]["image_type"]}, icon[1]) if icon else None
    allowed, card_urls = cited_urls(doc, env)
    simple = is_simple(doc)
    text = split_knowledge_sources(with_simple_note(without_page_offer(doc.get("text"))) if simple else without_page_offer(doc.get("text")), card_urls)    # 第4部: 知識カードの出典は「知識の出典」に分ける
    if pplan is not None:
        words = pplan["words"]
        named = pplan["named"]
    elif plan is not None:
        words = plan["words"]
        named = plan["named"]
    else:
        words = species_words(doc, env)
        named = [n for n, _th, w in _found(doc, env) if w]         # 第4部: 写真が取れなかった種の行は、本文に名前の出る種だけ
    page_doc = {"route": "guide", "question": doc.get("question"), "text": text, "species": [n for n, _ in sp_all],
                "markdown": True, "title": title, "species_words": words, "stop_headings": cfg()["stop_headings"], "named": named,
                **({"sections_plan": plan} if plan is not None and pplan is None else {}), **({"places_plan": pplan} if pplan is not None else {}),
                **({"place_photos": scenes, "icon_for": icon_for} if scenes else {}),
                **({"tiers": tiers, "icon_for": icon_for} if tiers else {})}
    mx = pp["max_embed_bytes"]
    html_text, _lines, shown = APG.build(page_doc, photo_for=photo_for, photo_credit=credit, csp=None,     # 2-3: CSP の meta を外す(ページの中のスクリプトのため。外のファイル・通信は使わない)
                                         max_bytes=mx["value"] if isinstance(mx, dict) else mx, linkify=True)
    simple_src, simple_notes = None, []
    if simple and not (tiers or {}).get("radar"):                 # [仮] 2026-12-25: 今までの形の答えにも、答えの文に出ている場所だけのレーダー
        html_text, simple_src, simple_notes = add_simple_radar(html_text, doc, env)
    label_of_rep = {APG.representative(n)["label"]: APG.representative(n)["name"] for n, _ in sp if APG.representative(n)}

    def credit_for(label):
        """2026-12-20 第2部の B: 写真の欄の 1 行(名前: クレジット)を、その写真の記録から作り直す。分からなければ None。"""
        if pplan is not None:
            for it in pplan["items"].values():
                if it["name"] == label and not it.get("dup_of"):
                    got = scene_of(label)
                    if got:
                        m = got[0]
                        return _scene_credit_text(label, m)
            for row in (tiers or {}).get("lower") or []:
                if row["name"] == label and row.get("scene"):
                    return _scene_credit_text(label, row["scene"][0])
        got = photo_for(label_of_rep.get(label, label)) or photo_for(label)
        if not got:
            return None
        plain = {k: v for k, v in got[0].items() if k != "_not_yet"}
        return f"{label}: {plan_page.author_credit(plain, gp)}"
    info = {"sections": plan is not None, "places": pplan is not None, "words": words, "hidden_places": (tiers or {}).get("hidden_named") or [],
            "radar_src": simple_src or (tiers or {}).get("radar_src"), "credit_for": credit_for,
            "derived": (plan or {}).get("derived") if plan is not None else ({} if pplan is not None else {n: "record" for n, _ in sp_all if n not in named}),
            "allowed_urls": sorted(allowed) if allowed is not None else None,
            "centers": {s["heading"]: s["center"] for s in (plan or {}).get("sections") or [] if s.get("center")}}
    from .page_publish_hook import PAGE_MARK                       # 第5部: 公開の前のフックが、このページだと分かる印
    html_text = html_text.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + NL + PAGE_MARK, 1)
    chk = check_page(html_text, info)                             # 第5部: 公開の前の自動の確かめ
    fname = cfg()["file"].format(brief=doc.get("brief") or "x", date=now.date().isoformat())
    out = (guide_photos.page_dir(env) if env else guide_photos.page_dir()) / (PP.policy()["page"]["sample_file"].format(file=fname) if candidates else fname)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_text, encoding="utf-8", newline="\n")
    path = str(Path(out).resolve())
    summary = page_summary(html_text, page_doc.get("_summary"), info)
    om = page_doc.get("_omitted") or {"over_limit": [], "no_photo": []}
    om = {**om, "unread_places": (pplan or {}).get("unread") or []}
    if not summary.get("no_photo"):                               # 2026-12-12 §3-6: 写真が取れなかった種はページに出さないので、作業の記録から(作り直しの返事で比べる)
        summary["no_photo"] = list(om.get("no_photo") or [])
    if not candidates:
        remember_page(doc, title, path, now, env, check=chk, summary=summary, sha=_sha(html_text), omitted=om, simple=simple)
    return {"path": path, "title": title, "simple": simple, "line": pp["reply_line"].format(path=path), "species": [{"name": n, "photo": x} for n, x in shown],
            "photos": sum(1 for _n, x in shown if x), "fetched": fetched, "check": chk, "omitted": om,
            "notes": [place_cfg()["title_line"].format(title=title)] + ([cfg()["simple"]["stderr"]] if simple else []) + simple_notes + APG.omitted_lines(om) + list((tiers or {}).get("warnings") or [])}


def _scene_credit_text(name, meta):
    """場所の写真の、写真の欄の 1 行(answer_page._scene_html と同じ決まった文。リンクの文字は除く)。"""
    from . import answer_page as APG
    return APG._scene_cfg()["credit"].format(name=name, author=meta["author"], license=meta["license"])


def _in_text_order(it):
    """場所の項目 → この場所の文に出る種(文に出る順。どこに出るか分からない種はうしろ)。"""
    names = [x["name"] for x in it["species"]]
    if not it.get("again"):
        return names
    order = it.get("hit_order") or []
    return sorted(dict.fromkeys(names + [x["name"] for x in it["again"]]), key=lambda n: order.index(n) if n in order else len(order))


def _add_radar(tiers, pplan):
    """イキモノレーダーの HTML を tiers["radar"] に(指示書 page-unify 2-3)。場所・段・様子・種はページの段と同じ値。"""
    from . import origins as OR
    from . import page_tiers as PT
    from . import radar as RD
    n = PT.policy()["max_species"]["value"]
    label = PT.policy()["labels"]["species"]
    # again: ほかの場所のブロックに写真を載せた種。写真は重ねないが、この場所の文にも出る種なので、マークの種には文の順で入れる(妙本寺のロウバイ。2026-12-27)
    sp_of = {it["name"]: _in_text_order(it) for it in pplan["items"].values() if not it.get("dup_of")}
    pts = [dict(u, species=(PT.policy()["labels"]["radar_species"] + ": " + "・".join(sp_of[u["name"]][:n])) if sp_of.get(u["name"]) else "") for u in tiers["upper"]]
    pts += [{"name": r["name"], "subject": r["subject"], "tier": "typical", "lat": r.get("lat"), "lon": r.get("lon"), "state": r.get("state"),
             "place_id": r.get("place_id"), "key": r.get("key"),
             "species": (label + ": " + "・".join(r["species"])) if r.get("species") else ""} for r in tiers["lower"]]
    pts += tiers.get("events") or []                             # 2026-12-23: 参加できるイベント(カレンダーのマーク)
    origin = OR.lookup(tiers["origin"]) if tiers.get("origin") else None
    tiers["radar"], tiers["radar_missing"] = RD.build(pts, origin)
    tiers["radar_css"] = RD.CSS


def line_cites(doc, env=None):
    """答えの行(印を外した文)→ その行が下書きで引いた事実の id の並び(2026-12-26 指示書 newyear 第6部 2)。
    答えの文からは印が消えているので、その資料の下書き(briefs/<id>.draft-<回>.md)のうち、印を外すと同じ文になる行を新しい回から探す。無ければ {}。"""
    from . import guide_brief as GB
    from . import guide_verify as GV
    if not doc.get("brief"):
        return {}
    from . import event_starts as ES
    from . import year_end_open as YE
    try:
        brief = GB.load(doc["brief"], env) or {}
    except (OSError, ValueError, TypeError):
        brief = {}
    want = {GV.strip_markers([ES.without_notes(YE.without_notes(ln), brief)]).strip(): ln.strip() for ln in (doc.get("text") or "").splitlines() if ln.strip()}   # 行事の名前の中の空白の有無で外れないように、同じ形にそろえて比べる
    rx = re.compile(GV.cfg()["draft"]["marker_re"])
    num = lambda p: int(re.search(r"\.draft-(\d+)\.md$", p.name).group(1))
    out = {}
    for p in sorted((p for p in GB.brief_dir(env).glob(f"{doc['brief']}.draft-*.md") if re.search(r"\.draft-\d+\.md$", p.name)), key=num, reverse=True):
        try:
            rows = p.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for row in rows:
            ids = [i for m in rx.finditer(row) for i in re.findall(r"[A-Z]\d+", m.group(0))]
            key = ES.without_notes(GV.strip_markers([row]).strip(), brief)
            if ids and key in want:
                out.setdefault(want[key], list(dict.fromkeys(ids)))
    return out


def _tier_plan(doc, pplan, env=None):
    """ページの段の計画(page_tiers.page_plan)。資料が読めない・段の節が無いときは None(今までのページ)。"""
    from . import guide_brief as GB
    from . import page_tiers as PT
    try:
        brief = (GB.load(doc.get("brief"), env) or {}) if doc.get("brief") else {}
    except (OSError, ValueError, TypeError):
        return None
    names = [it["name"] for it in pplan["items"].values() if not it.get("dup_of")]
    got = PT.page_plan(brief, doc.get("text") or "", names, line_cites(doc, env))
    if got is not None:
        got["warnings"] = PT.badge_conflicts(brief, doc.get("text") or "", got["typical_names"], doc.get("cited"))
        from . import event_picks as EP
        got["events"] = EP.marks(brief, doc.get("text") or "")
        got["radar_src"] = {**PT.radar_sources(brief), **EP.radar_sources(brief)}                # 2026-12-20 第2部: レーダーの数字の確かめ(C)の出どころ(資料から)
    return got


def _sha(text):
    import hashlib
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def cited_urls(doc, env=None):
    """第4部・第5部: 合格した下書きの印([F…]・[K…])の事実・カードの URL → (使ってよい URL の集合, 知識カードの URL の集合)。
    印の記録が無い答え(この直しの前に合格したもの)は (None, 空)。"""
    ids = doc.get("cited")
    if ids is None:
        return None, set()
    from . import guide_brief as GB
    try:
        brief = GB.load(doc.get("brief"), env) or {}
    except (OSError, ValueError, TypeError):
        return None, set()
    by = {r.get("id"): r for r in (brief.get("facts") or []) + (brief.get("seasonal_obs") or []) + (brief.get("cards") or [])}
    allowed, cards = set(), set()
    for i in ids:
        r = by.get(i)
        if r and r.get("url"):
            allowed.add(r["url"])
            if str(i).startswith("K"):
                cards.add(r["url"])
    return allowed, cards - {by[i]["url"] for i in ids if i in by and not str(i).startswith("K") and by[i].get("url")}


# ---- 第5部: 公開の前の自動の確かめ(ページの HTML を読み直して見る。作った手順とは別に数える) ----

_H2 = re.compile(r"<h2>(.*?)</h2>", re.S)
_CARD = re.compile(r'<li class="(?:photo|bird)"><div class="ph ph\d+" role="img" aria-label="([^"]*)"></div>')   # 2026-12-12: 部品名は photo(古いページは bird)
_PLACE = re.compile(r'<section class="place">(.*?)</section>', re.S)
_NOTE = re.compile(r'<p class="note">(.*?)</p>', re.S)
_PHOTO_CREDITS = re.compile(r'<section class="photo-credits">.*?</section>', re.S)      # 2026-12-17: 写真の作者・ライセンスの欄(事実の出典とは別)
_FIGURE = re.compile(r'<figure class="place-photo">.*?</figure>', re.S)
_TAG = re.compile(r"<[^>]+>")


def _plain(s):
    import html as H
    return H.unescape(_TAG.sub("", s or ""))


def page_parts(html_text):
    """ページの HTML → {"head": 先頭(最初の見出しより前), "sections": [{heading, html}]}。"""
    m = re.search(r"<main>(.*)</main>", html_text or "", re.S)
    body = _PHOTO_CREDITS.sub("", m.group(1) if m else (html_text or ""))
    heads = list(_H2.finditer(body))
    out = {"head": body[: heads[0].start()] if heads else body, "sections": []}
    for k, h in enumerate(heads):
        end = heads[k + 1].start() if k + 1 < len(heads) else len(body)
        out["sections"].append({"heading": _plain(h.group(1)), "html": body[h.end(): end]})
    return out


def _section_text(sec_html):
    """項目の本文の文字(写真のカードと注記を除く)。"""
    t = re.sub(r'<ul class="(?:photos|birds)">.*?</ul>', "", sec_html, flags=re.S)
    t = _NOTE.sub("", _FIGURE.sub("", t))
    return _plain(t)


HIDDEN_PLACE_ERROR = "出さない場所(対象の日より前に閉まる・見頃を過ぎた・古い)のブロックがあります: {name}"


def check_page(html_text, info):
    """→ {ok, errors: [{code, text}]}。info: {sections(総合ページか), words {和名: [語]}, derived {和名: 場所}, allowed_urls, centers {見出し: 種}}。
    1. どの写真も、その種の名前(語)が本文に出る項目の中にある(総合ページでない・項目の外の写真は、本文のどこかに名前が出るか、名前の出る名所の記録の種)
    2. 写真が取れなかった種の行に、本文に出ない種が無い  3. 出典に、本文で使っていない出典が無い  4. 項目の中心の種と写真の種が違うとき、そのことが書かれている"""
    S = sec_cfg()
    E = S["check"]["errors"]
    from . import answer_page as APG
    pc = APG.cfg()
    parts = page_parts(html_text)
    stops = set(cfg()["stop_headings"]) | {S["knowledge_heading"]}
    body_secs = []
    for s in parts["sections"]:
        if s["heading"] in stops:
            break
        body_secs.append(s)
    head_text = _section_text(parts["head"])
    whole = head_text + "\n".join(_section_text(s["html"]) for s in body_secs)
    words = info.get("words") or {}
    derived = info.get("derived") or {}
    errs = []

    def named_in(name, text):                                        # species-reading §5: 長いカタカナの語の一部は「名前が出た」に数えない
        return any(kata_in(w, text) for w in (words.get(name) or [name]))

    def placed_ok(name, sec_text, sec_html):
        if named_in(name, sec_text):
            return True
        d = derived.get(name)
        if d and not info.get("sections"):                         # 総合ページでない答え: 名前の出る名所の記録の種(今までどおり)
            return True
        if d == "fallback":
            return S["fallback_note"] in _plain(sec_html) or not info.get("sections")
        if d:
            return d in sec_text and (S["derived_note"] in _plain(sec_html) or not info.get("sections"))
        return False
    import html as _H
    page_cards = {_H.unescape(x) for x in _CARD.findall(html_text or "")}
    for s in body_secs:
        st = _section_text(s["html"])
        photo_sec = s["heading"] == pc["photo_heading"] and not info.get("sections")   # 総合ページでない答えの、本文の前の「写真」
        for name in _CARD.findall(s["html"]):
            import html as H
            name = H.unescape(name)
            ok = placed_ok(name, whole, s["html"] + parts["head"]) if photo_sec else placed_ok(name, st, s["html"])
            if not ok and info.get("places") and not info.get("sections"):   # 2026-12-12(outside-species): 導入文にだけ名前の出る種は最初の節の最後
                ok = named_in(name, head_text)
            if not ok:
                errs.append({"code": "photo_outside", "text": E["photo_outside"].format(name=name, heading=s["heading"])})
        center = (info.get("centers") or {}).get(s["heading"])
        cards = [x for x in _CARD.findall(s["html"])]
        if center and cards and center not in cards and not (info.get("places") and center in page_cards):   # 場所ごとのブロック: 同じ種は最初の場所だけなので、ページのどこかにあればよい
            notes = " ".join(_plain(n) for n in _NOTE.findall(s["html"]))
            if center not in notes:
                errs.append({"code": "substitute_unsaid", "text": E["substitute_unsaid"].format(heading=s["heading"], center=center)})
    if info.get("places"):                                           # 2026-12-12 §3-3: 場所ごとのブロックのページ。写真は、その種の名前が出る場所のブロックの中だけ
        import html as H
        for m in _PLACE.finditer(html_text or ""):
            sec = m.group(1)
            h3 = re.search(r"<h3>(.*?)</h3>", sec, re.S)
            where = _plain(h3.group(1)) if h3 else ""
            st = _section_text(re.sub(r'<p class="aside">.*?</p>', "", sec, flags=re.S))
            for name in _CARD.findall(sec):
                name = H.unescape(name)
                if not named_in(name, st):
                    errs.append({"code": "photo_outside", "text": E["photo_outside"].format(name=name, heading=where)})
        # 場所のブロックの外の写真(節の最後の写真)は、上の項目ごとの確かめで見る(総合ページ。2026-12-12 からそれ以外のページも:
        # 指示書 page-layout-outside-species)。見出しより前(見出しの無いページの最後を含む)の写真は、下の先頭の写真の確かめで見る
    for name in _CARD.findall(parts["head"]):                        # 先頭(見出しの前)の写真
        if info.get("sections") or not placed_ok(name, whole, parts["head"]):
            errs.append({"code": "photo_outside", "text": E["photo_outside"].format(name=name, heading=pc["photo_heading"])})
    prefix = pc["no_photo_names"].split("{")[0]
    for n in _NOTE.findall(parts["head"]):
        t = _plain(n)
        if t.startswith(prefix):
            for name in t[len(prefix):].split("・"):
                if name and not named_in(name, whole):
                    errs.append({"code": "no_photo_not_in_body", "text": E["no_photo_not_in_body"].format(name=name)})
    for m in _PLACE.finditer(html_text or ""):                       # 2026-12-19 指示書 page-unify 2-2: 出さない場所(閉まる・過ぎた・古い)のブロックがある
        h3 = re.search(r"<h3>(.*?)</h3>", m.group(1), re.S)
        if h3 and _plain(h3.group(1)) in (info.get("hidden_places") or []):
            errs.append({"code": "hidden_place", "text": HIDDEN_PLACE_ERROR.format(name=_plain(h3.group(1)))})
    allowed = info.get("allowed_urls")
    if allowed is not None:
        src_html = "".join(s["html"] for s in parts["sections"] if s["heading"] in stops)
        for u in re.findall(r'<a href="([^"]+)"', src_html):
            import html as H
            u = H.unescape(u)
            if u not in allowed:
                errs.append({"code": "source_not_used", "text": E["source_not_used"].format(url=u)})
    errs += radar_errors(html_text, info)
    return {"ok": not errs, "errors": errs}


RADAR_ERROR = "イキモノレーダーの数字「{number}」が{label}の出どころにありません({where})"
CREDIT_ERROR = "写真の欄のクレジットが、写真の記録から作った文と違います: {got}(記録から: {want})"
_CREDIT_LI = re.compile(r"<li>(.*?)</li>", re.S)
_LINK = re.compile(r"\s*<a [^>]*>.*?</a>", re.S)


def radar_errors(html_text, info):
    """2026-12-20 指示書 biyori-auto 第2部: イキモノレーダーと写真の欄の確かめ(コンシェルの map_check と同じ考え方)。
    A・C は radar.check(資料から作った出どころ info["radar_src"] と、radar.FIXED)。レーダーがあって出どころが無ければ C は全部落ちる。
    B: 写真の欄(photo-credits)の各行が、その写真の記録から作った文(info["credit_for"]。author_credit(meta))と一字一句同じ。"""
    from . import radar as RD
    errs = []
    if RD.part_of(html_text) is not None:
        for e in RD.check(html_text, info.get("radar_src") or {}):
            errs.append({"code": "radar_" + e["kind"], "text": RADAR_ERROR.format(number=e["number"], label=e["label"], where=e["where"]),
                         "place": e.get("place")})
    credit_for = info.get("credit_for")
    m = re.search(r'<section class="photo-credits">(.*?)</section>', html_text or "", re.S)
    if m and credit_for:
        for li in _CREDIT_LI.findall(m.group(1)):
            got = _plain(_LINK.sub("", li)).strip()
            label = got.split(": ", 1)[0]
            want = credit_for(label)
            if want != got:
                errs.append({"code": "radar_B", "text": CREDIT_ERROR.format(got=got, want=want)})
    return errs


def page_summary(html_text, built=None, info=None):
    """第6部: ページの中身の要約(作り直したときに、何を変えたかを言うため)。{sections: [{heading, photos}], head_photos, no_photo, sources}"""
    import html as H
    S = sec_cfg()
    parts = page_parts(html_text)
    stops = set(cfg()["stop_headings"]) | {S["knowledge_heading"]}
    secs, srcs = [], []
    for s in parts["sections"]:
        if s["heading"] in stops:
            srcs += [H.unescape(u) for u in re.findall(r'<a href="([^"]+)"', s["html"])]
            continue
        secs.append({"heading": s["heading"], "photos": [H.unescape(x) for x in _CARD.findall(s["html"])]})
    from . import answer_page as APG
    prefix = APG.cfg()["no_photo_names"].split("{")[0]
    nop = []
    for n in _NOTE.findall(parts["head"]):
        t = _plain(n)
        if t.startswith(prefix):
            nop = [x for x in t[len(prefix):].split("・") if x]
    places = []                                                       # 2026-12-12: 場所ごとのブロック
    for m in _PLACE.finditer(html_text or ""):
        h3 = re.search(r"<h3>(.*?)</h3>", m.group(1), re.S)
        places.append({"name": _plain(h3.group(1)) if h3 else "", "photos": [H.unescape(x) for x in _CARD.findall(m.group(1))]})
    out = {"sections": secs, "head_photos": [H.unescape(x) for x in _CARD.findall(parts["head"])], "no_photo": nop, "sources": srcs}
    if places:
        out["places"] = places
    return out


# ---- 段階81 の続き 5: ページの題(資料から決める。AI に書かせない) ----

def _longest_in(text, names):
    k = cfg()["min_word_chars"]                            # 設定は 1 回だけ読む(同じ結果。名前ごとに読まない)
    hits = [n for n in names if n and len(n) >= k and n in text]
    return max(hits, key=len) if hits else None


def _themes_in(text, t, env=None):
    """質問の文に出るテーマの語(長い語から、重ならないように。文に出た順)。テーマの語の一覧は 1 字の語も見る。"""
    from . import guide_photos
    table = guide_photos.load_table(env) if env else guide_photos.load_table()
    mc = cfg()["min_word_chars"]
    from . import species_alias
    words = set(t["theme_words"]) | {w for w in list(cfg().get("aliases") or {}) + list(table) + species_alias.canonical_names() if len(w) >= mc}
    hira = species_alias.table_hiragana()             # 段階82 第1部: 種の表のひらがなの書き方(「あじさい」)は、認識した種の名前(アジサイ)で題に出す
    words |= {w for w in hira if len(w) >= mc}
    rest, found = text, []
    for w in sorted(words, key=len, reverse=True):
        for m in re.finditer(re.escape(w), rest):
            if w in hira and not species_alias.short_ok(text, m.start(), m.end()):
                continue
            found.append((m.start(), hira.get(w, w)))
        rest = rest.replace(w, "\0" * len(w))
    return list(dict.fromkeys(w for _p, w in sorted(found)))     # 同じ語は 1 回(段階82 第1部: 「ツバキとツバキとサザンカ」にしない)


def _place_of(q, brief, t, env=None):
    """質問の文の場所: 候補の名所(括弧の前の名前も)・名所の辞書の最長の名前。なければ文頭の地名らしい語(日付・テーマの語は除く)。"""
    names = []
    for x in brief.get("candidates") or []:
        if isinstance(x, dict) and x.get("name"):
            names += [x["name"], re.split(r"[(（]", x["name"])[0]]
    place = _longest_in(q, names)
    if not place:
        from . import ask
        place = _longest_in(q, ask.place_names())
    if not place:
        m = re.match(t["lead_place_re"], q)
        w = m.group(1) if m else None
        if w and not any(d in w for d in t["date_words"]) and not _themes_in(w, t, env):
            place = w
    return place


def title_for(doc, env=None):
    """資料(質問の文・候補の名所・対象・出発地・質問の型)から、ページの題を決める(語と形は guide_page.title)。
    既定の形は「<出発地から> <場所> <日付の語>の<テーマ>の<見どころ・おすすめなど>」(ないものは省く)。字数の上限を超えたら質問の文。"""
    return _title(doc, env)[0]


def _title(doc, env=None, origin_head=True):
    """→ (題, 題に使った出発地か None)。origin_head=False(ページの題。2026-12-15 本人の決定): 出発地を題の頭に付けない
    (page_title が括弧の中に「横浜から」として入れる)。"""
    from . import guide_brief as GB
    t = cfg()["title"]
    q = (doc.get("question") or "").strip()
    try:
        brief = GB.load(doc.get("brief"), env) or {}
    except (OSError, ValueError, TypeError):
        brief = {}
    q = (brief.get("question") or q).strip()
    origin = brief.get("origin") if brief.get("origin_source") in t["origin_sources"] and brief.get("origin") and brief.get("origin") in q else None
    # 2026-12-15(本人の決定。12/15 の報告 9章 6番): 「横浜駅から」の「横浜」を場所として読まない(出発地の言い方を先に外す)
    q_wo = re.sub(re.escape(origin) + t["origin_strip_re"], "", q, count=1) if origin else q
    place = _place_of(q_wo, brief, t, env)
    rest = q_wo.replace(place, "") if place else q_wo
    if not origin_head:
        origin_used, origin = origin, None
    else:
        origin_used = origin
    date = next((w for w in t["date_words"] if w in rest), None)
    topic = next((w for w in t["topic_words"] if w in rest), None)
    themes = _themes_in(rest, t, env)
    subs = brief.get("subjects") or []
    theme = themes[0] if themes else (t["subject_words"].get(subs[0]) if len(subs) == 1 and not place else None)   # 場所の質問に聞かれていないテーマを足さない
    fmt = t["by_kind"].get(brief.get("intent")) or t["by_kind"].get(brief.get("route"))
    title = None
    if fmt and ("{theme" not in fmt or theme) and ("{themes}" not in fmt or len(themes) >= 2) and ("{place_no}" not in fmt or place or theme):
        event = next((w for w in t["event_words"] if w in rest), t["event_words"][-1])
        title = fmt.format(place_sp=(place + " ") if place else "", place_no=(place + "の") if place else "", theme=theme or "",
                           theme_no=(theme + "の") if theme else "", themes="と".join(themes),
                           themes_dot=("・".join(themes) + "の") if themes else ((theme + "の") if theme else ""), event=event).strip()
    if not title:
        head = " ".join(x for x in ((t["origin_fmt"].format(origin=origin) if origin else None), place) if x)
        if theme and any(w in rest for w in t["seen_words"]):
            tail = (date if date == t["date_words"][-1] else "") + t["seen_fmt"].format(theme=theme)
            joint = "で" if place else " "
        else:
            tail = "の".join(x for x in (date, theme if theme != topic else None, topic or t["default_topic"]) if x)
            joint = " " if (date or not place) else "の"             # 「高尾山 今週末の見どころ」「八ヶ岳の見どころ」
        title = (head + joint + tail) if head else tail
    if title == theme and not place and topic and topic != theme:      # 2026-12-15(本人の決定): 「梅の名所を教えて」は「梅」でなく「梅の名所」(質問の形に合う題)
        title = theme + "の" + topic
    return (title if len(title) <= t["max_chars"] else (q or title)), origin_used


# ---- 段階81 の続き 1: ページを頼まれたときの最後の文(決まった短い案内 + ページのリンク) ----

def last_page_path(env=None):
    from .paths import data_path
    return data_path(cfg()["reply"]["last_file"], env)


def remember_page(doc, title, path, now, env=None, check=None, summary=None, sha=None, omitted=None, simple=False):
    """ページを、合格した最終の文(doc)から作ったことを覚える(案内の文を受け入れる条件)。
    指示書 weekend-page-sections 第5部: 確かめの結果(check)と HTML の sha256、第6部: 中身の要約(summary)。
    同じ質問のページをもう送っていた(案内の文がある)ときは、その要約を prev に残す(作り直したときに何を変えたかを言うため。ページの材料にはしない)。"""
    p = last_page_path(env)
    p.parent.mkdir(parents=True, exist_ok=True)
    prev = None
    try:
        old = json.loads(p.read_text(encoding="utf-8"))
        from . import answer_page as APG                 # 前のページが有効期間(page.valid_hours)の中のときだけ(来週の同じ質問は作り直しではない)
        fresh = timedelta(0) <= now - datetime.fromisoformat(old["saved_at"]) <= timedelta(hours=APG.cfg()["valid_hours"])
        if fresh and old.get("question") == doc.get("question") and (old.get("reply") or old.get("prev")):
            prev = {"summary": old.get("summary"), "title": old.get("title"), "url": old.get("url")} if old.get("reply") else old.get("prev")
    except (OSError, ValueError, TypeError, KeyError):
        pass
    p.write_text(json.dumps({"saved_at": now.isoformat(), "brief": doc.get("brief"), "final_saved_at": doc.get("saved_at"),
                             "question": doc.get("question"), "title": title, "path": path, "reply": None, "check": check,
                             "summary": summary, "sha256": sha, "prev": prev, **({"simple": True} if simple else {}),
                             "omitted": omitted}, ensure_ascii=False, indent=1), encoding="utf-8")   # 2026-12-12 §3-6: ページに出さない作業の記録


def _load_page(now, env=None):
    """直前のページの記録。合格した最終の文(いま有効なもの)から作ったものだけ。なければ None。"""
    try:
        d = json.loads(last_page_path(env).read_text(encoding="utf-8"))
        saved = datetime.fromisoformat(d["saved_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    g = load_last(now, env)
    if not g or g.get("brief") != d.get("brief") or g.get("saved_at") != d.get("final_saved_at"):
        return None                                      # ページのあとに別の答えを作った・最終の文が古い
    if now < saved or saved < datetime.fromisoformat(g["saved_at"]):
        return None
    return d


class ReplyError(ValueError):
    pass


def page_reply(url, now, env=None):
    """→ 利用者に送る最後の文(決まった案内 + リンク)。url を省くとページのファイルの場所。覚えて、検査で受け入れる。"""
    r = cfg()["reply"]
    d = _load_page(now, env)
    if d is None:
        raise ReplyError(r["no_page"])
    if url:
        url = url.strip()
        if not re.fullmatch(r["url_re"], url):
            raise ReplyError(r["bad_url"])
    chk = d.get("check")
    if chk and not chk.get("ok"):                        # 指示書 weekend-page-sections 第5部: 確かめに外れたページは公開しない(何が外れたかを書く)
        if url:
            raise ReplyError(sec_cfg()["check"]["publish_refused"])
        text = sec_cfg()["check"]["failed_reply"].format(title=d["title"], reasons="".join(e["text"] + "。" for e in chk["errors"]), url=d["path"])
    elif d.get("prev"):                                  # 第6部: 同じ質問のページを作り直したときは、何を変えたかを書く(最初と同じ文にしない)
        text = r["rebuilt"].format(title=d["title"], changes=change_text((d["prev"] or {}).get("summary"), d.get("summary")), url=url or d["path"])
    else:
        text = r["text"].format(title=d["title"], url=url or d["path"])
    if d.get("simple") and not (chk and not chk.get("ok")):   # [仮] 2026-12-25: 今までの形の答えのページ(リンクの行の前に 1 文)
        head, _nl, last = text.rpartition("\n")
        text = head + cfg()["simple"]["note"] + "\n" + last
    d["reply"] = text
    if url:
        d["url"] = url
    last_page_path(env).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return text


def change_text(prev, cur):
    """第6部: 前のページの要約と今のページの要約 → 何を変えたかの短い文(最大 reply.max_changes 文)。変わっていなければ reply.unchanged。"""
    R = cfg()["reply"]
    prev, cur = prev or {}, cur or {}
    where_prev = {}
    for n in prev.get("head_photos") or []:
        where_prev.setdefault(n, None)
    for s in prev.get("sections") or []:
        for n in s.get("photos") or []:
            where_prev.setdefault(n, s["heading"])
    out = []
    for s in cur.get("sections") or []:
        moved = [n for n in s.get("photos") or [] if n in where_prev and where_prev[n] != s["heading"]]
        added = [n for n in s.get("photos") or [] if n not in where_prev]
        if moved:
            out.append(R["change_moved"].format(names="・".join(moved), heading=s["heading"]))
        if added:
            out.append(R["change_added"].format(names="・".join(added), heading=s["heading"]))
    now_all = set(cur.get("head_photos") or []) | {n for s in cur.get("sections") or [] for n in s.get("photos") or []}
    gone = [n for n in where_prev if n not in now_all]
    if gone:
        out.append(R["change_removed"].format(names="・".join(gone)))
    nop = [n for n in prev.get("no_photo") or [] if n not in (cur.get("no_photo") or [])]
    if nop:
        out.append(R["change_no_photo"].format(names="・".join(nop)))
    src_gone = [u for u in prev.get("sources") or [] if u not in (cur.get("sources") or [])]
    src_new = [u for u in cur.get("sources") or [] if u not in (prev.get("sources") or [])]
    if src_gone or src_new:
        out.append(R["change_sources"].format(removed=len(src_gone), added=len(src_new)))
    if not out:
        return R["unchanged"]
    mx = R["max_changes"]
    return "".join(out[: mx["value"] if isinstance(mx, dict) else mx])


def photo_reply(names, url, now, env=None):
    """段階82 第4部 4.5: 写真を指摘されて直したあとの最後の文(決まった短い文 + リンク)。
    種ごとに、今のキャッシュの写真が今日点検で可なら「替えました」、写真がなければ「外しました」、どちらでもなければ「そのまま」。"""
    from . import guide_photos
    r = cfg()["reply"]
    d = _load_page(now, env)
    if d is None:
        raise ReplyError(r["no_page"])
    if url:
        url = url.strip()
        if not re.fullmatch(r["url_re"], url):
            raise ReplyError(r["bad_url"])
    table = guide_photos.load_table(env) if env else guide_photos.load_table()
    checks = guide_photos.load_checks(env)
    parts = []
    for n in dict.fromkeys(names or []):
        row = table.get(n)
        tid = str(int(row["taxon_id"])) if row else None
        has = bool(row) and guide_photos.has_cache(row["taxon_id"], env)
        chk = checks.get(tid) if tid else None
        hist = (chk or {}).get("history") or []
        if not has:
            parts.append(r["photo_removed"].format(name=n))
        elif chk and chk.get("verdict") == "ok" and any(h.get("verdict") == "ng" for h in hist):
            parts.append(r["photo_replaced"].format(name=n))
        else:
            parts.append(r["photo_kept"].format(name=n))
    text = r["photo_fixed"].format(title=d["title"], changes="".join(parts), url=url or d["path"])
    d["reply"] = text
    last_page_path(env).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return text


def accepts_reply(message, now=None, env=None):
    """送るメッセージが、ask page-reply が出した案内の文と一致するか(空白の違いは見ない)。"""
    d = _load_page(now or datetime.now().astimezone(), env)
    t = (d or {}).get("reply")
    return bool(t) and loose(t) == loose(message)


def loose(s):
    """段階85 第4部 1: 決まった文と比べる形。空白・改行・行の頭の記号(「- 」「* 」「> 」「・」)・リンクの書き方
    (<URL>・[文字](URL)・URL だけの行の括弧)の違いを見ない。"""
    s = s or ""
    s = re.sub(r"\[[^\]]*\]\((https?://[^)\s]+)\)", r"\1", s)
    s = re.sub(r"<(https?://[^>\s]+)>", r"\1", s)
    s = re.sub(r"(?m)^\s*(?:[-*>・→]|\d+\.)\s*", "", s)
    s = re.sub(r"(?m)^[(（](https?://[^\s)）]+)[)）]\s*$", r"\1", s)
    return re.sub(r"\s+", "", s)


def url_end(u):
    """URL の終わりの位置: 対になる開きかっこの無い「)」の前まで(「…html)」の閉じかっこは文のもの。「File:A_(B).jpg」のかっこは URL のもの)。"""
    depth = 0
    for i, ch in enumerate(u):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return i
    return len(u)


def linkify(escaped):
    """エスケープ済みの文の中の URL をリンクにする(http・https だけ)。"""
    def rep(m):
        n = url_end(m.group(0))
        u, rest = m.group(0)[:n].replace("&amp;", "&"), m.group(0)[n:]
        return link(u, u) + rest if safe_url(u) else m.group(0)
    return URL_RE.sub(rep, escaped)


__all__ = ["load_last", "newest", "species", "make", "esc", "title_for", "page_reply", "photo_reply", "accepts_reply"]
