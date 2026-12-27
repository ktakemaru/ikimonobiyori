"""段階64 第4部 3: 答えの型(時期と場所・町の名前・知識)ごとの写真つきの単独 HTML ページ。通信しない。

- 材料は直前の `ask answer` の答えの本文と、答えの記録(種・名所)。新しい事実を足さない。文は書き換えない。
- 写真は種の代表写真だけ(guide_photos のキャッシュにあるもの)。季節で絞った質問(「冬から春の桜」)は、その季節の種だけ。
- 安全: すべての文字を html.escape。JavaScript なし。CSP。写真は data URI。リンクは http・https だけ。手書きの図を使わない。
語は data/ask/season_place.yaml の page。"""
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from .park_page import CSS, esc, link, safe_url
from .paths import data_path
from .photo_pool import PhotoPool

URL_RE = re.compile(r"https?://\S+")
NL = "\n"


def cfg():
    from . import season_place as SP
    return SP.cfg()["page"]


def last_path(env=None):
    return data_path(cfg()["last_file"], env)


def remember(res, now, env=None):
    """ask answer の答え(計画の型以外)を、写真つきページのために覚える(データ置き場。有効期間は page.valid_hours)。"""
    if res.get("route") not in cfg()["routes"]:
        return
    p = last_path(env)
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = {"schema": "ikimonobiyori-last-answer/1", "saved_at": now.isoformat(), "route": res["route"], "question": res.get("question"),
           "workdir": res.get("workdir"), "text": res.get("text"), "season_place": res.get("season_place"), "town": res.get("town")}
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


def load_last(now, env=None):
    try:
        doc = json.loads(last_path(env).read_text(encoding="utf-8"))
        saved = datetime.fromisoformat(doc["saved_at"])
    except (OSError, ValueError, KeyError):
        return None
    if now < saved or now - saved > timedelta(hours=cfg()["valid_hours"]):
        return None
    return doc


def species_for(doc):
    """ページに写真を載せる種(答えの型ごと。最大 page.max_species)。季節で絞った知識の質問は、その季節の種だけ。"""
    return species_all(doc)[: cfg()["max_species"]]


def species_over(doc):
    """上限(page.max_species)を超えて載せなかった種。"""
    return species_all(doc)[cfg()["max_species"]:]


def species_all(doc):
    from . import season_place as SP
    q = doc.get("question") or ""
    if doc.get("species") is not None:                    # 段階81 第2部: ガイドの答え(新しい形)は、文に出る種を呼び出し側が決める
        return list(doc["species"])
    if doc.get("route") in ("knowledge", "chat"):
        names = SP.season_species_names(q) or [x["name"] for x in SP.resolve_all(q)]
    elif doc.get("route") == "season_place":
        names = list((doc.get("season_place") or {}).get("species") or [])
    else:
        names = []
    return list(names)


def representative(name):
    """段階81 の追記: 総称の種(ツツジ・バラなど)の代表の種・品種 {name, label, reason}。なければ None。"""
    return (cfg().get("representatives") or {}).get(name)


def photo_with_representative(name, photo_for):
    """→ (写真 (メタ, バイト列) か None, 代表 {name, label} か None)。その名前の写真がなく、代表の写真があるときだけ代表。"""
    got = photo_for(name)
    if got:
        return got, None
    r = representative(name)
    if r:
        got = photo_for(r["name"])
        if got:
            return got, r
    return None, None


def photo_card(name, got, rep, img, photo_credit, say):
    """写真のカード: 見出しは種の名前、説明は(代表なら「写真は○○」)撮影者・ライセンスと元のページのリンク。状態(開花など)は出さない(段階81 の追記)。"""
    from . import guide
    c = cfg()
    meta = got[0]
    commons = meta.get("source") == guide.load_policy()["photos"]["commons"]["source_id"]
    cap = esc(photo_credit(meta))
    if rep:
        cap = esc(c["representative_caption"].format(label=rep["label"])) + "。" + cap
    if meta.get("photo_page"):
        cap += "(" + link(meta["photo_page"], c["photo_link_commons"] if commons else c["photo_link"]) + ")"
    return f'<li class="photo">{img}<h3>{say(name)}</h3><p class="credit">{cap}</p></li>'


def title_of(doc):
    c = cfg()
    sp = species_for(doc)
    fmt = c["title"].get(doc.get("route"))
    if not fmt or (("{species}" in fmt) and not sp):
        return c["title_fallback"].format(question=(doc.get("question") or "").strip())
    return fmt.format(species="・".join(sp), town=(doc.get("town") or {}).get("town") or "")


def body_html(text, say, linkify=False):
    """答えの本文 → HTML(見出し・箇条・段落・リンク)。文はそのまま(書き換えない)。"""
    c = cfg()
    out, items = [], []

    def flush():
        if items:
            out.append('<ul class="park-facts">' + "".join(f"<li>{x}</li>" for x in items) + "</ul>")
            items.clear()
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            flush()
            continue
        m = re.fullmatch(r"\*\*(.+?)\*\*(.*)", line)
        if m:
            flush()
            out.append(f"<h3>{say(m.group(1) + m.group(2))}</h3>")
        elif line in c["section_words"] or (len(line) <= 12 and not re.search(r"[。:：、(（]", line) and not URL_RE.match(line)):
            flush()
            out.append(f"<h2>{say(line)}</h2>")
        elif URL_RE.fullmatch(line):
            if safe_url(line):
                items.append(link(line, line))
        elif line.startswith(("・", "- ")):
            items.append(_linkify(say(line.lstrip("・- ").strip())) if linkify else say(line.lstrip("・- ").strip()))
        elif line.startswith("|"):
            if not re.fullmatch(r"\|[-|\s]+\|", line):
                items.append(say(" ".join(x.strip() for x in line.strip("|").split("|"))))
        else:
            flush()
            out.append(f"<p>{say(line)}</p>")
    flush()
    return "\n".join(out)


def _linkify(escaped):
    from .guide_answer_page import linkify
    return linkify(escaped)


_HEAD = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


def md_blocks(text):
    """段階81 の続き 2: Markdown の答えの文 → 塊の一覧 [{kind: h2|h3|p|ul, texts: [文]}]。
    「## 見出し」は見出し、「- 」「・」は箇条、それ以外の行は段落。太字の印(**)は残し、表示で太字にする(見出しでは外す)。"""
    c = cfg()
    out, items = [], []

    def flush():
        if items:
            out.append({"kind": "ul", "texts": list(items)})
            items.clear()
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            flush()
            continue
        m = _HEAD.match(line)
        if m:
            flush()
            out.append({"kind": "h2" if len(m.group(1)) <= 2 else "h3", "texts": [_unbold(m.group(2))]})
        elif line in c["section_words"]:
            flush()
            out.append({"kind": "h2", "texts": [line]})
        elif URL_RE.fullmatch(line):
            if safe_url(line):
                items.append(line)
        elif line.startswith(("・", "- ", "* ")):
            items.append(re.sub(r"^(・|- |\* )\s*", "", line))
        else:
            flush()
            out.append({"kind": "p", "texts": [line]})
    flush()
    return out


def _unbold(t):
    return re.sub(r"\*\*(.+?)\*\*", r"\1", t or "")


def _inline(t, say):
    """段階81 の続き(本人の判断 2026-11-12): **…** を太字にする。検査用の文の一覧には印を外した文を残す。"""
    say(_unbold(t))
    parts = re.split(r"\*\*(.+?)\*\*", t)
    return _linkify("".join(f"<strong>{esc(x)}</strong>" if i % 2 else esc(x) for i, x in enumerate(parts)))


def _block_html(b, say):
    if b["kind"] == "ul":
        return '<ul class="park-facts">' + "".join(f"<li>{_inline(t, say)}</li>" for t in b["texts"]) + "</ul>"
    t = b["texts"][0]
    return f"<{b['kind']}>{_inline(t, say) if b['kind'] == 'p' else say(t)}</{b['kind']}>"


def build(doc, *, photo_for, photo_credit, csp, max_bytes, linkify=False):
    """→ (HTML, 検査用の文の一覧, 載せた種 [(種名, 写真あり)])。photo_for(和名) → (メタ, バイト列) か None。
    doc["markdown"] が真(ガイドの答え。段階81 の続き)なら、見出し・箇条を Markdown として読み、
    写真は種の名前が出る段落のすぐ後ろに置く(doc["species_words"] {種名: [文の中の語]})。どの段落にもない種の写真はまとめて本文の前。"""
    if doc.get("markdown") and doc.get("places_plan"):            # 指示書 page-layout-20261212: 場所ごとのブロック
        return _build_places(doc, photo_for=photo_for, photo_credit=photo_credit, csp=csp, max_bytes=max_bytes)
    if doc.get("markdown") and doc.get("sections_plan"):          # 指示書 weekend-page-sections 第2部: 総合ページは項目ごと
        return _build_sections(doc, photo_for=photo_for, photo_credit=photo_credit, csp=csp, max_bytes=max_bytes)
    if doc.get("markdown"):
        return _build_md(doc, photo_for=photo_for, photo_credit=photo_credit, csp=csp, max_bytes=max_bytes)
    c = cfg()
    lines = []

    def say(s):
        lines.append(s)
        return esc(s)
    title = title_of(doc)
    body = [f"<h1>{say(title)}</h1>"]
    pool = PhotoPool(max_bytes)
    shown, cards, nophoto, over = [], [], [], list(species_over(doc))
    for name in species_for(doc):
        got, rep = photo_with_representative(name, photo_for)
        img = pool.tag(got[0], got[1], name) if got else None
        if img is None:                                        # 写真が取れなかった種は名前だけの行(手描きの図にしない)。埋め込む大きさの上限で載せなかった種は上限の行
            (over if got else nophoto).append(name)
            shown.append((name, False))
            continue
        cards.append(photo_card(name, got, rep, img, photo_credit, say))
        shown.append((name, True))
    text_html = body_html(doc.get("text") or "", say, linkify=linkify)
    if cards:                                                  # 写真は本文の前(本文の最後は出典)
        body.append(f"<h2>{say(c['photo_heading'])}</h2>")
        body.append(f'<p class="note">{say(c["photo_note"])}</p>')
        body.append('<ul class="photos">' + "".join(cards) + "</ul>")
    doc["_omitted"] = omitted(over, nophoto)                   # 2026-12-12(指示書 page-layout-20261212 §3-6): 上限・写真なしの種はページに出さず、作業の記録へ
    body.append(text_html)
    body.append(f'<p class="note">{say(c["footer"])}</p>')
    page = ("<!DOCTYPE html>\n<html lang=\"ja\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f'<meta http-equiv="Content-Security-Policy" content="{esc(csp)}">\n'
            f"<title>{esc(title)}</title>\n<style>{CSS}\n{pool.css()}</style>\n</head>\n<body>\n<main>\n"
            + "\n".join(body) + "\n</main>\n</body>\n</html>\n")
    return page, lines, shown


def _cards_for(names, photo_for, photo_credit, pool, say, shown, nophoto, over):
    cards = []
    for name in names:
        got, rep = photo_with_representative(name, photo_for)
        img = pool.tag(got[0], got[1], name) if got else None
        if img is None:
            (over if got else nophoto).append(name)
            shown.append((name, False))
            continue
        cards.append(photo_card(name, got, rep, img, photo_credit, say))
        shown.append((name, True))
    return cards


def _build_md(doc, *, photo_for, photo_credit, csp, max_bytes):
    c = cfg()
    lines = []

    def say(s):
        lines.append(s)
        return esc(s)
    title = doc.get("title") or title_of(doc)
    names = species_for(doc)
    words = doc.get("species_words") or {}
    stops = set(doc.get("stop_headings") or ())
    blocks = md_blocks(doc.get("text") or "")
    placed, at = set(), {}                                      # 種 → その名前が最初に出る塊の番号(出典などの見出しより前だけ)
    for i, b in enumerate(blocks):
        if b["kind"] in ("h2", "h3") and b["texts"][0] in stops:
            break
        if b["kind"] in ("h2", "h3"):
            continue
        blob = _unbold("".join(b["texts"]))
        for n in names:
            if n not in placed and any(w and w in blob for w in (words.get(n) or [n])):
                placed.add(n)
                at.setdefault(i, []).append(n)
    rest = [n for n in names if n not in placed]
    pool = PhotoPool(max_bytes)
    shown, nophoto, over = [], [], list(species_over(doc))
    body = [f"<h1>{say(title)}</h1>"]
    top_cards = _cards_for(rest, photo_for, photo_credit, pool, say, shown, nophoto, over)
    inline = {i: _cards_for(ns, photo_for, photo_credit, pool, say, shown, nophoto, over) for i, ns in at.items()}
    if doc.get("named") is not None:                            # 指示書 weekend-page-sections 第4部: 写真が取れなかった種の行は、本文に名前の出る種だけ
        nophoto = [n for n in nophoto if n in set(doc["named"])]
    if top_cards or any(inline.values()):
        body.append(f'<p class="note">{say(c["photo_note"])}</p>')
    if top_cards:
        body.append(f"<h2>{say(c['photo_heading'])}</h2>")
        body.append('<ul class="photos">' + "".join(top_cards) + "</ul>")
    doc["_omitted"] = omitted(over, nophoto)                   # 2026-12-12 §3-6: ページに出さず、作業の記録へ
    for i, b in enumerate(blocks):
        body.append(_block_html(b, say))
        if inline.get(i):
            body.append('<ul class="photos">' + "".join(inline[i]) + "</ul>")
    body.append(f'<p class="note">{say(c["footer"])}</p>')
    order = {n: k for k, n in enumerate(names)}
    shown.sort(key=lambda x: order.get(x[0], len(order)))
    return _page(title, body, csp, pool), lines, shown


def _build_sections(doc, *, photo_for, photo_credit, csp, max_bytes):
    """指示書 weekend-page-sections 第2〜4部: 総合ページ。写真は、その種の名前が出る項目(見出しから次の見出しまで)の最後に置く。
    先頭にまとめない。項目のどこにも名前の出ない種は載せない。写真が取れなかった種の行は、本文に名前の出る種だけ。
    項目の中心の種(いちばん多く名前が出る種)の写真が無く、ほかの種の写真だけあるときは、そのことを項目に書く。"""
    from . import guide_answer_page as GAP
    c, S = cfg(), GAP.sec_cfg()
    lines = []

    def say(s):
        lines.append(s)
        return esc(s)
    plan = doc["sections_plan"]
    title = doc.get("title") or title_of(doc)
    blocks = md_blocks(doc.get("text") or "")
    cap = c["max_species"]
    pool = PhotoPool(max_bytes)
    shown, nophoto, over, used = [], [], [], 0
    after = {}                                                  # 項目の最後の塊の番号 → その後ろに置く HTML
    summary = []
    for s in plan["sections"]:
        if not s["blocks"]:
            continue
        names = []
        for x in s["species"]:
            if used >= cap:
                over.append(x["name"])
                shown.append((x["name"], False))
                continue
            used += 1
            names.append(x["name"])
        sec_shown = []
        cards = _cards_for(names, photo_for, photo_credit, pool, say, sec_shown, nophoto, over)
        shown += sec_shown
        with_photo = [n for n, ok in sec_shown if ok]
        parts = []
        if cards:
            parts.append('<ul class="photos">' + "".join(cards) + "</ul>")
            kinds = {x["derived"] for x in s["species"] if x["name"] in with_photo}
            if "fallback" in kinds:
                parts.append(f'<p class="note">{say(S["fallback_note"])}</p>')
            elif any(k for k in kinds):
                parts.append(f'<p class="note">{say(S["derived_note"])}</p>')
            center = s.get("center")
            if center and center not in with_photo and with_photo:
                parts.append(f'<p class="note">{say(S["substitute_note"].format(shown="・".join(with_photo), center=center))}</p>')
        if parts:
            after[s["blocks"][-1]] = "\n".join(parts)
        summary.append({"heading": s["heading"], "photos": with_photo})
    named = set(plan.get("named") or [])
    nophoto = [n for n in nophoto if n in named]                # 第4部: 本文に名前の出る種だけ
    over = [n for n in over if n in named]
    body = [f"<h1>{say(title)}</h1>"]
    if any(ok for _n, ok in shown):
        body.append(f'<p class="note">{say(c["photo_note"])}</p>')
    doc["_omitted"] = omitted(over, nophoto)                   # 2026-12-12 §3-6: ページに出さず、作業の記録へ
    for i, b in enumerate(blocks):
        body.append(_block_html(b, say))
        if after.get(i):
            body.append(after[i])
    body.append(f'<p class="note">{say(c["footer"])}</p>')
    doc["_summary"] = {"sections": summary, "no_photo": nophoto}
    return _page(title, body, csp, pool), lines, shown


def _pick_place_photos(plan, photo_for, P):
    """場所ごとに写真の種を選ぶ(写真の無い種は除く)。上限は場所ごと(max_per_place)と全体(max_total)。
    全体の上限に当たったら、各場所に min_per_place 枚を残し、枚数の多い場所(同じなら後ろの場所)から 1 枚ずつ減らす。
    → ({"塊:箇条": [(種, 写真, 代表)]}, 上限で載せなかった種, 写真が取れなかった種)"""
    from .guide_answer_page import _limit
    per, total, keep = _limit(P["max_per_place"]), _limit(P["max_total"]), _limit(P["min_per_place"])
    picks, over, nophoto = {}, [], []
    groups = list(plan["items"].items()) + [(f"x{h}", {"species": xs}) for h, xs in (plan.get("extra") or {}).items()]   # x<見出しの塊>: 総合ページの項目の最後の写真
    for key, it in groups:
        got_list = []
        for x in it["species"]:
            got, rep = photo_with_representative(x["name"], photo_for)
            if not got:
                nophoto.append(x["name"])
            elif len(got_list) >= per:
                over.append(x["name"])
            else:
                got_list.append((x["name"], got, rep))
        picks[key] = got_list
    keys = list(picks)
    n = sum(len(v) for v in picks.values())
    while n > total:
        cand = [k for k in keys if len(picks[k]) > keep]
        if not cand:
            break
        k = max(reversed(cand), key=lambda k: len(picks[k]))
        over.append(picks[k].pop()[0])
        n -= 1
    return picks, over, nophoto


def _build_places(doc, *, photo_for, photo_credit, csp, max_bytes):
    """指示書 page-layout-20261212(本人の決定 2026-12-12): 見出し(題)→ 導入文 → 場所ごとのブロック(場所名・補足・状況の文・その場所の写真)
    → これから(同じ形)→ 注意 → 出典 → 知識の出典。文は書き換えない(並びと見出しだけ)。
    総合ページ(指示書 page-layout-followup §3): 紅葉・花・野鳥の見出しの下に場所のブロックを並べる。同じ場所の 2 回目の文は
    最初のブロックに続けて置く。場所の文の外にだけ名前の出る種の写真は、その項目の最後。項目の中心の種の写真が無く、ほかの写真が
    あるときの言い換えの文(sections.substitute_note)は、中心の種の名前が出るブロック(なければ項目の最後)に置く。
    上限で載せなかった種・写真が取れなかった種はページに出さない(doc["_omitted"] に残す。作業の記録)。"""
    from . import guide_answer_page as GAP
    c, P = cfg(), GAP.place_cfg()
    lines = []

    def say(s):
        lines.append(s)
        return esc(s)
    plan = doc["places_plan"]
    title = doc.get("title") or title_of(doc)
    blocks = md_blocks(doc.get("text") or "")
    if doc.get("tiers"):                                        # 2026-12-19 指示書 page-unify 2-2: 段のあるページは、上の段も場所ごとの種を max_species まで
        from . import page_tiers as PT
        P = {**P, "max_per_place": PT.policy()["max_species"]}
    picks, over, nophoto = _pick_place_photos(plan, photo_for, P)
    pool = PhotoPool(max_bytes)
    keys = list(picks)
    scenes, credits = _scenes(plan, doc.get("place_photos") or {}, pool), []      # 2026-12-17: 場所の代表写真のあるブロック(種の写真は丸いアイコン)
    icon_for = doc.get("icon_for")
    for k in scenes:
        extra = [(x["name"], *photo_with_representative(x["name"], photo_for)) for x in plan["items"][k].get("again") or []]
        picks[k] = [(n, (icon_for and icon_for(rep["name"] if rep else n, got)) or got, rep) for n, got, rep in picks.get(k, []) + [e for e in extra if e[1]]]
    tags = {}
    order = [(k, 0) for k in keys if picks[k]] + [(k, j) for k in keys for j in range(1, len(picks[k]))]   # 埋め込みの上限でも、各場所の 1 枚目を先に
    for k, j in order:
        name, got, _rep = picks[k][j]
        tags[(k, j)] = pool.tag(got[0], got[1], name)
        if tags[(k, j)] is None:
            over.append(name)
    shown = []
    for k in keys:
        for j, (name, _got, _rep) in enumerate(picks[k]):
            shown.append((name, bool(tags.get((k, j)))))
    shown += [(n, False) for n in nophoto]
    moved = {}
    for i, key in plan["into"].items():
        moved.setdefault(key, []).append(i)
    dups = {}                                                   # 総合ページ: 最初のブロック → 同じ場所の 2 回目以降の箇条
    for key, it in plan["items"].items():
        if it.get("dup_of"):
            dups.setdefault(it["dup_of"], []).append(key)
    S = GAP.sec_cfg()
    with_photo = {name for k in picks for j, (name, _g, _r) in enumerate(picks[k]) if tags.get((k, j))}
    sec_of, cur_h = {}, None                                    # 塊 → その項目の見出しの塊
    for i, b in enumerate(blocks):
        if b["kind"] == "h2":
            cur_h = i
        sec_of[i] = cur_h
    sec_photos = {}
    for k in picks:
        h = int(k[1:]) if k.startswith("x") else sec_of.get(int(k.split(":")[0]))
        sec_photos.setdefault(h, set()).update(name for j, (name, _g, _r) in enumerate(picks[k]) if tags.get((k, j)))
    subst, said = {}, set()                                     # 見出しの塊 → 言い換えの文(中心の種の写真が無く、ほかの写真がある)
    for h, center in (plan.get("centers") or {}).items():
        if center not in with_photo and sec_photos.get(h):
            subst[h] = S["substitute_note"].format(shown="・".join(n for n in _ordered(picks, tags, h, sec_of) if n != center), center=center)

    def subst_html(h, key=None, here=()):
        """here: このブロックに載せた写真の種。ブロックの中に置くときは、節のほかの場所の種を並べない(2026-12-26)。"""
        if h not in subst or h in said:
            return ""
        if key is not None and not any(x["name"] == plan["centers"][h] for x in plan["items"][key]["species"]) \
                and plan["centers"][h] not in _unbold(plan["items"][key].get("body") or ""):
            return ""
        said.add(h)
        mine = [n for n in here if n != plan["centers"][h]]
        return f'<p class="note">{say(S["substitute_note"].format(shown="・".join(mine), center=plan["centers"][h]) if mine else subst[h])}</p>'

    T = doc.get("tiers")                                        # 2026-12-19 指示書 page-unify 2-2: 上の段・下の段

    def place_html(key, h=None):
        it = plan["items"][key]
        out = ['<section class="place">', f"<h3>{say(it['name'])}</h3>"]
        if T and it["name"] in T["typical_names"]:              # 上の段の、例年の目安の場所
            out.append(f'<p class="tier-badge">{say(T["badge"])}</p>')
        if it.get("meta"):
            out.append(f'<p class="place-meta">{say(it["meta"])}</p>')
        if it.get("body"):
            out.append(f"<p>{_inline(it['body'], say)}</p>")
        for d in dups.get(key, []):                             # 同じ場所の 2 回目の文(文は変えない)
            if plan["items"][d].get("meta"):
                out.append(f'<p class="place-meta">{say(plan["items"][d]["meta"])}</p>')
            if plan["items"][d].get("body"):
                out.append(f"<p>{_inline(plan['items'][d]['body'], say)}</p>")
        here = [(name, got, rep, tags[(key, j)]) for j, (name, got, rep) in enumerate(picks.get(key) or []) if tags.get((key, j))]
        if key in scenes:
            out.append(_scene_html(it["name"], *scenes[key], credits, say))
            cards = [_icon_card(name, got, rep, img, photo_credit, credits, say) for name, got, rep, img in here]
        else:
            cards = [photo_card(name, got, rep, img, photo_credit, say) for name, got, rep, img in here]
        if cards:
            ul = '<ul class="photos">' + "".join(cards) + "</ul>"
            out.append(f'<div class="icons">{ul}</div>' if key in scenes else ul)
        note = subst_html(h, key, [n for n, _g, _r, _i in here]) if cards else ""
        if note:
            out.append(note)
        for i in moved.get(key, []):
            out.append(f'<p class="aside">{_inline(blocks[i]["texts"][0], say)}</p>')
        out.append("</section>")
        return "\n".join(out)

    def end_of_section(h):
        """項目(節)の最後: 場所の文の外にだけ名前の出る種の写真と、まだ書いていない言い換えの文(総合ページ。2026-12-12 からそれ以外のページも)。"""
        if h is None or h in ended:
            return
        ended.add(h)
        key = f"x{h}"
        cards = [photo_card(name, got, rep, tags[(key, j)], photo_credit, say) for j, (name, got, rep) in enumerate(picks.get(key) or []) if tags.get((key, j))]
        if cards:
            body.append('<ul class="photos">' + "".join(cards) + "</ul>")
            if cur is not None:
                cur["photos"] += [n for j, (n, _g, _r) in enumerate(picks.get(key) or []) if tags.get((key, j))]
        note = subst_html(h)
        if note:
            body.append(note)
    def lower_html():
        """下の段「例年の見頃にあたる場所」: 場所の代表写真(小さめ)・例年見られる種の丸い写真。種の名前はカードの文にも書く(ページの確かめ)。"""
        tiers_done.add(1)
        more = [f'<p class="more">{say(T["more_line"])}</p>'] if T.get("more_line") else []
        if not T["lower"]:                                      # 場所が 1 つも無ければ、見出しと札を出さず「ほかに」の行だけ(2026-12-26)
            return more
        out = [f"<h2>{say(T['lower_heading'])}</h2>"]
        if len(T["lower"]) != 1:                                # 場所が 1 つだけなら、同じ札が続けて並ぶので場所の側だけに出す(2026-12-26)
            out.append(f'<p class="tier-badge">{say(T["badge"])}</p>')
        out += [f'<div class="tier-typical{" small" if T["small"] else ""}">']
        for row in T["lower"]:
            out += ['<section class="place">', f"<h3>{say(row['name'])}</h3>", f'<p class="tier-badge">{say(T["badge"])}</p>']
            if row.get("meta"):
                out.append(f'<p class="place-meta">{say(row["meta"])}</p>')
            if row.get("typical"):
                out.append(f"<p>{say(row['typical'])}</p>")
            if row.get("event_note"):                           # 2026-12-27: 対象の日より後に始まる行事
                out.append(f'<p class="note">{say(row["event_note"])}</p>')
            if row.get("open_note"):                            # 2026-12-26: 年末年始の開園は未確認
                out.append(f'<p class="note">{say(row["open_note"])}</p>')
            if row.get("scene"):
                img = pool.tag(row["scene"][0], row["scene"][1], _scene_cfg()["alt"].format(name=row["name"]))
                if img:
                    out.append(_scene_html(row["name"], row["scene"][0], img, credits, say))
            if row.get("species"):
                out.append(f'<p class="species-label">{say(T["species_label"] + ": " + "・".join(row["species"]))}</p>')
                cards = []
                for n in row["species"]:
                    got, rep = photo_with_representative(n, photo_for)
                    if not got:
                        continue
                    got = (icon_for and icon_for(rep["name"] if rep else n, got)) or got
                    img = pool.tag(got[0], got[1], n)
                    if img:
                        cards.append(_icon_card(n, got, rep, img, photo_credit, credits, say))
                if cards:
                    out.append('<div class="icons"><ul class="photos">' + "".join(cards) + "</ul></div>")
                if row.get("species_source"):
                    out.append(f'<p class="credit">{say(row["species_source"])}</p>')
            out.append("</section>")
        out.append("</div>")
        return out + more
    tiers_done = set()
    n_lead = next((i for i, b in enumerate(blocks) if b["kind"] != "p"), len(blocks))   # 先頭の段落の並び = 導入文(答えの結論)
    body = [f"<h1>{say(title)}</h1>"]
    for i in range(n_lead):                                     # 導入文は題のすぐ下
        body.append(f'<p class="lead">{_inline(blocks[i]["texts"][0], say)}</p>')
    if T and T.get("radar"):                                    # 2-3: イキモノレーダー(最初の文のすぐ後)
        body.append(T["radar"])
    if scenes or (T and any(r.get("scene") for r in T["lower"])):
        body.append(f'<p class="note">{say(_scene_cfg()["note"])}</p>')
    elif any(ok for _n, ok in shown):
        body.append(f'<p class="note">{say(c["photo_note"])}</p>')
    if T:
        body.append(f'<p class="tier-head">{say(T["this_year_head"])}</p>')
    summary, cur, h_now, ended = [], None, None, set()
    for i in range(n_lead, len(blocks)):                        # 見出しの前に場所の箇条があっても、場所のブロックにする
        b = blocks[i]
        if i in plan["into"]:
            continue
        if b["kind"] == "h2":
            end_of_section(h_now if h_now is not None else -1)  # 見出しの無いページ(出典の見出しだけ): 場所の外にだけ名前の出る種は出典の前(extra[-1])
            heading = plan["rename"].get(i, b["texts"][0])
            if T and not tiers_done and (heading in T["before"] or heading in GAP.cfg()["stop_headings"]):
                body.extend(lower_html())                       # 下の段は「注意」(無ければ出典)の前
                if heading not in T["before"] and T["notices"]:
                    body.append(f"<h2>{say(T['before'][0])}</h2>")
                    body.extend(f'<p class="aside">{say(x)}</p>' for x in T["notices"])
            h_now = i
            cur = {"heading": heading, "photos": []}
            summary.append(cur)
            body.append(f"<h2>{say(cur['heading'])}</h2>")
            if T and heading in T["before"]:
                body.extend(f'<p class="aside">{say(x)}</p>' for x in T["notices"])   # 閉まる場所の理由(答えの注意に無いものだけ)
            continue
        if b["kind"] == "ul" and any(f"{i}:{k}" in plan["items"] for k in range(len(b["texts"]))):
            rest = []
            for k, t in enumerate(b["texts"]):
                key = f"{i}:{k}"
                if key not in plan["items"]:
                    rest.append(t)
                    continue
                if plan["items"][key].get("dup_of"):            # 同じ場所の 2 回目: 最初のブロックに入れた
                    continue
                if rest:
                    body.append(_block_html({"kind": "ul", "texts": rest}, say))
                    rest = []
                body.append(place_html(key, h_now))
                if cur is not None:
                    cur["photos"] += [n for j, (n, _g, _r) in enumerate(picks.get(key) or []) if tags.get((key, j))]
            if rest:
                body.append(_block_html({"kind": "ul", "texts": rest}, say))
            continue
        if b["kind"] == "p" and i in plan["aside"]:
            body.append(f'<p class="aside">{_inline(b["texts"][0], say)}</p>')
            continue
        body.append(_block_html(b, say))
    end_of_section(h_now if h_now is not None else -1)          # 見出しの無いページ: 場所の外にだけ名前の出る種はページの最後(extra[-1])
    if T and not tiers_done:
        body.extend(lower_html())
        if T["notices"]:
            body.append(f"<h2>{say(T['before'][0])}</h2>")
            body.extend(f'<p class="aside">{say(x)}</p>' for x in T["notices"])
    if credits:                                                 # 出典の欄の続き: 場所の写真とアイコンの作者・ライセンス・元のページ
        body.append(f'<section class="photo-credits"><h3>{say(_scene_cfg()["credits_heading"])}</h3><ul>'
                    + "".join(f"<li>{x}</li>" for x in dict.fromkeys(credits)) + "</ul></section>")
    body.append(f'<p class="note">{say(c["footer"])}</p>')
    named = set(plan.get("named") or [])
    doc["_omitted"] = omitted([n for n in over if n in named], [n for n in nophoto if n in named])
    doc["_summary"] = {"sections": summary, "no_photo": []}
    css = _scene_cfg()["css"] if scenes or T else ""
    if T:
        css += NL + T["css"] + NL + (T.get("radar_css") or "")
    return _page(title, body, csp, pool, css), lines, shown


def _scene_cfg():
    from . import place_photos
    return place_photos.policy()["page"]


def _scenes(plan, photos, pool):
    """場所の代表写真(2026-12-17 本人の決定)→ {"塊:箇条": (写真のメタ, 画像のタグ)}。種の写真より先に埋め込む。上限で入らないものは載せない。"""
    S, out = _scene_cfg(), {}
    for key, it in plan["items"].items():
        if key in photos and not it.get("dup_of") and len(out) < S["max_places"]["value"]:
            meta, data = photos[key]
            img = pool.tag(meta, data, S["alt"].format(name=it["name"]))
            if img:
                out[key] = (meta, img)
    return out


def _source_link(meta):
    from . import guide
    c = cfg()
    commons = "commons.wikimedia.org" in meta["photo_page"] or meta.get("source") == guide.load_policy()["photos"]["commons"]["source_id"]
    return link(meta["photo_page"], c["photo_link_commons"] if commons else c["photo_link"])


def _scene_html(name, meta, img, credits, say):
    """場所の写真(横幅いっぱい)。承認していない写真(見本だけ)には印を付ける。作者・ライセンスは出典の欄。"""
    from . import place_photos
    credits.append(say(_scene_cfg()["credit"].format(name=name, author=meta["author"], license=meta["license"])) + " " + _source_link(meta))
    cap = f'<figcaption>{say(place_photos.policy()["candidate_mark"])}</figcaption>' if meta.get("candidate") else ""
    return f'<figure class="place-photo">{img}{cap}</figure>'


def _icon_card(name, got, rep, img, photo_credit, credits, say):
    """種の丸いアイコン: 種の名前だけを添え、撮影者・ライセンスは出典の欄。代表の種の写真・咲く前の場所の花の断りは、アイコンの下にも書く。"""
    from . import guide_answer_page as GAP
    meta, notes = got[0], []
    if rep:
        notes.append(cfg()["representative_caption"].format(label=rep["label"]))
    if meta.get("_not_yet"):
        notes.append(GAP.cfg()["not_yet"]["note"])
    plain = {k: v for k, v in meta.items() if k != "_not_yet"}
    credits.append(say(f"{rep['label'] if rep else name}: {photo_credit(plain)}") + (" " + _source_link(meta) if meta.get("photo_page") else ""))
    return f'<li class="photo">{img}<h3>{say(name)}</h3>' + "".join(f'<p class="credit">{say(n)}</p>' for n in notes) + "</li>"


def _ordered(picks, tags, h, sec_of):
    """見出しの塊 h の項目に載せた写真の種(ページの順)。"""
    out = []
    for k in picks:
        hk = int(k[1:]) if k.startswith("x") else sec_of.get(int(k.split(":")[0]))
        if hk == h:
            out += [name for j, (name, _g, _r) in enumerate(picks[k]) if tags.get((k, j))]
    return list(dict.fromkeys(out))


def omitted(over, nophoto):
    """2026-12-12(指示書 page-layout-20261212 §3-6): ページに出さない作業の記録 {over_limit: [上限で載せなかった種], no_photo: [写真が取れなかった種]}。"""
    return {"over_limit": list(dict.fromkeys(over)), "no_photo": list(dict.fromkeys(nophoto))}


def remember_omitted(page, path, om, now, env=None):
    """指示書 page-layout-followup §5(本人の決定 2026-12-12): 答えのページ以外(鳥だけ・花だけのページ、今までの形の計画のページ、
    公園の鳥のページ)の作業メモ(写真が取れなかった種)を、作業の記録 logs/last_guide_page.json の omitted_by_page[page] に残す。
    同じファイルの答えのページの記録(page_reply・公開前のフックが読む sha256 など)は変えない(上書きすると、作ったばかりの
    答えのページを公開できなくなるため)。"""
    from . import guide_answer_page as GAP
    p = GAP.last_page_path(env)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            d = {}
    except (OSError, ValueError):
        d = {}
    d.setdefault("omitted_by_page", {})[page] = {"saved_at": now.isoformat(), "path": str(path), "omitted": om}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def omitted_lines(om):
    """作業の記録の行(ask page の標準エラー。利用者に送らない)。語は season_place.yaml の guide_page.places。"""
    from . import season_place as SP
    P = SP.cfg()["guide_page"]["places"]
    om = om or {}
    out = []
    if om.get("over_limit"):
        out.append(P["omitted_over"].format(names="・".join(om["over_limit"])))
    if om.get("no_photo"):
        out.append(P["omitted_no_photo"].format(names="・".join(om["no_photo"])))
    return out


def _page(title, body, csp, pool, css=""):
    css = pool.css() + (NL + css if css else "") + NL + "main a { overflow-wrap: anywhere; }"      # 2026-12-25: 出典の長い URL がスマホの幅(390px)からはみ出さないように折り返す
    return ("<!DOCTYPE html>\n<html lang=\"ja\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            + (f'<meta http-equiv="Content-Security-Policy" content="{esc(csp)}">\n' if csp else "")      # 2026-12-19: ガイドの答えのページは CSP なし(イキモノレーダーのスクリプト)
            + f"<title>{esc(title)}</title>\n<style>{CSS}\n{css}</style>\n</head>\n<body>\n<main>\n"
            + "\n".join(body) + "\n</main>\n</body>\n</html>\n")


def make(doc, now, env=None):
    """直前の答えのページを作ってデータ置き場に書く。→ {path, line, species}"""
    from . import ask, guide, guide_page, guide_photos, plan_page
    pol = guide.load_policy()
    gp = pol["photos"]
    pp = ask.load_policy()["plan_page"]
    table = guide_photos.load_table(env) if env else guide_photos.load_table()
    alias = pp.get("photo_aliases") or {}

    def photo_for(name):
        row = table.get(alias.get(name, name)) or table.get(name)
        if not row:
            return None
        return guide_photos.load_photo(row["taxon_id"], env) if env else guide_photos.load_photo(row["taxon_id"])

    def credit(meta):
        return plan_page.author_credit(meta, gp)                 # 状態(開花など)は出さない(段階81 の追記)
    mx = pp["max_embed_bytes"]
    html_text, _lines, shown = build(doc, photo_for=photo_for, photo_credit=credit, csp=pp["csp"], max_bytes=mx["value"] if isinstance(mx, dict) else mx)
    out = (guide_photos.page_dir(env) if env else guide_photos.page_dir()) / cfg()["file"].format(kind=doc.get("route"), date=now.date().isoformat())
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_text, encoding="utf-8", newline="\n")
    path = str(Path(out).resolve())
    om = doc.get("_omitted") or omitted([], [])
    return {"path": path, "line": pp["reply_line"].format(path=path), "species": [{"name": n, "photo": x} for n, x in shown],
            "omitted": om, "notes": omitted_lines(om)}
