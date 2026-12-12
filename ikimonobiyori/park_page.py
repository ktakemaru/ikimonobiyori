"""公園ごとに「見られる鳥」を写真つきで見せる単独の HTML ページ(段階38。指示書 docs/stage38-instructions.md 3-3)。

- 材料は文章の答えと同じ facts.json(`ikimonobiyori.ask facts`)の野鳥の候補(park_birds)だけ。新しい事実を足さない。
- 公園ごとの節に、その公園の鳥を並べる。各鳥: 写真(無ければ「写真なし」)・和名・なぜ今か・材料の日付と出典。
  写真には撮影者名・ライセンスを表示し、写真のページ(iNaturalist または Commons)へリンクする。
- 各公園の節に、対象の日の開園・休み(closed_on)、最近の記録の日付、公園のページへのリンク。
- ページに 1 回だけ「写真は種の代表写真で、その公園で撮られたものではありません」。
- 安全: すべての文字を html.escape。JavaScript なし。CSP。写真は data URI で埋め込む(1 枚の HTML で開ける)。リンクは http・https だけ。
- 通信しない。写真はキャッシュ(guide_photos)にあるものだけ。文はすべて data/ask/policy.yaml の park_page から作る。
- 検査用の文の一覧(check_lines)も返す(撮影者名・ライセンスの表記は写真の情報なので検査に入れない)。"""
import html
import re
from datetime import date
from urllib.parse import urlsplit

from .photo_pool import PhotoPool

MIME = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
WEEKDAYS = "月火水木金土日"
CSS = """
:root { color-scheme: light; --fg: #1d2a24; --muted: #51605a; --faint: #6b7872; --bg: #f6f7f4; --card: #ffffff; --line: #c9d1cb; --accent: #1f5f4a; }
* { box-sizing: border-box; }
body { margin: 0; font-family: "Hiragino Sans", "Yu Gothic", "Meiryo", sans-serif; color: var(--fg); background: var(--bg); line-height: 1.65; }
main { max-width: 64rem; margin: 0 auto; padding: 1rem; }
h1 { font-size: 1.55rem; margin: 0.5rem 0; }
h2 { font-size: 1.25rem; margin: 2rem 0 0.5rem; border-bottom: 2px solid var(--accent); padding-bottom: 0.25rem; }
.meta, .note { color: var(--muted); font-size: 0.9rem; margin: 0.2rem 0; }
.park-facts { margin: 0.3rem 0 0.6rem; padding-left: 1.2rem; font-size: 0.95rem; }
.photos { display: grid; grid-template-columns: repeat(auto-fill, minmax(11.5rem, 1fr)); gap: 0.7rem; padding: 0; margin: 0; list-style: none; }
.photo { background: var(--card); border: 1px solid var(--line); border-radius: 0.5rem; padding: 0.55rem; }
.place { margin: 0.9rem 0 1.2rem; }
.place h3 { font-size: 1.12rem; margin: 0.2rem 0 0.1rem; }
.place-meta { color: var(--muted); font-size: 0.88rem; margin: 0 0 0.3rem; }
.place > p { margin: 0.2rem 0 0.5rem; }
.aside { color: var(--muted); font-size: 0.92rem; border-left: 3px solid var(--line); padding-left: 0.6rem; margin: 0.8rem 0; }
.lead { background: var(--card); border: 1px solid var(--line); border-radius: 0.5rem; padding: 0.7rem 0.9rem; margin: 0.5rem 0; font-size: 1.05rem; }
.nophoto { display: flex; align-items: center; justify-content: center; aspect-ratio: 4 / 3; border: 1px dashed var(--line); border-radius: 0.3rem; color: var(--muted); font-size: 0.85rem; }
.photo h3 { font-size: 1.05rem; margin: 0.35rem 0 0.1rem; }
.why { margin: 0; font-size: 0.9rem; }
.src { margin: 0.15rem 0 0; color: var(--muted); font-size: 0.8rem; }
.credit { margin: 0.25rem 0 0; color: var(--faint); font-size: 0.72rem; line-height: 1.3; overflow-wrap: anywhere; }
a { color: var(--accent); }
@media (max-width: 30rem) { main { padding: 0.6rem; } .photos { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.5rem; } h1 { font-size: 1.3rem; } }
@media print { body { background: #fff; } .photo, .place { break-inside: avoid; } }
"""
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"


def esc(x):
    return html.escape(str(x), quote=True)


def safe_url(url):
    if not isinstance(url, str) or any(c.isspace() or ord(c) < 32 for c in url):
        return None
    p = urlsplit(url)
    return url if p.scheme.lower() in ("http", "https") and p.netloc else None


def link(url, text):
    u = safe_url(url)
    return f'<a href="{esc(u)}" rel="noopener noreferrer">{esc(text)}</a>' if u else esc(text)


def _v(x):
    return x["value"] if isinstance(x, dict) and "value" in x else x


def _years_ago(iso, dates):
    """記録の日から対象の日までの年数(整数。端数は切り捨て)。"""
    d = date.fromisoformat(str(iso)[:10])
    ref = dates[0] if dates else date.today()
    return ref.year - d.year - ((ref.month, ref.day) < (d.month, d.day))


def _md(iso):
    d = date.fromisoformat(str(iso)[:10])
    return f"{d.month}/{d.day}"


def short_author(meta, author_re):
    import re
    a = html.unescape(meta.get("attribution") or "")            # 応答の表記が文字参照(&amp; など)を含むことがある。表示のときにもう一度だけ escape する
    m = re.match(author_re, a)
    return m.group(1) if m else a


def parks(facts, policy):
    """ページに載せる公園(野鳥の候補のうち、鳥の一覧があるもの。答えと同じ順。上限は policy の max_parks)。"""
    b = (facts.get("subjects") or {}).get("birds") or {}
    alias = policy.get("aliases") or {}
    out = []
    for c in b.get("candidates") or []:
        if not c.get("park_birds"):
            continue
        seen, birds = set(), []
        for x in c["park_birds"]:
            if x["name"] in alias:                              # 段階39 A-7: 亜種・別名は種に丸める（taxon_id・学名は丸めた名前で引き直す）
                x = {**x, "name": alias[x["name"]], "taxon_id": None, "scientific_name": None}
            if x["name"] not in seen:
                seen.add(x["name"])
                birds.append(x)
        out.append({**c, "park_birds": birds})
    return out[: policy["max_parks"]["value"]]


def parse_answer(text, names, policy):
    """答えの文章(検査を通ったもの)から、結論・順位・避ける場所・確かさの補足を取り出す(段階39 A-7)。
    → {"conclusion": 文, "ranked": [公園名(順位順)], "avoid": [文], "confidence": [文]}。ページは答えの結論と順位をそのまま使う。"""
    t = policy["answer_parse"]
    lines = [l.rstrip() for l in str(text).splitlines()]
    first = next((i for i, l in enumerate(lines) if re.match(t["rank_re"], l.strip())), None)
    ranked = []
    for l in lines:
        m = re.match(t["rank_re"], l.strip())
        if m:
            hit = next((n for n in names if n in m.group(1)), None)
            if hit and hit not in ranked:
                ranked.append(hit)
    head = lines[:first] if first is not None else []
    head = [l.strip() for l in head if l.strip() and l.strip() not in t["section_heads"]]
    conclusion = "".join(head)

    def section(title):
        for i, l in enumerate(lines):
            if l.strip() == title:
                out = []
                for x in lines[i + 1:]:
                    if not x.strip():
                        break
                    out.append(x.strip())
                return out
        return []
    return {"conclusion": conclusion, "ranked": ranked, "avoid": section(t["avoid_title"]), "confidence": section(t["confidence_title"])}


def build(facts, *, policy, photo_for, author_re, commons_source_id, now, care=(), answer=None):
    """facts.json → (HTML, 検査用の文の一覧, 載せた鳥 {公園: [(和名, 写真あり)]})。photo_for(鳥) → (メタデータ, バイト列) か None。"""
    t = policy["text"]
    lines = []

    def say(s):
        lines.append(s)
        return esc(s)
    dates = [date.fromisoformat(x) for x in facts.get("dates") or []]
    dtxt = "・".join(f"{d.month}/{d.day}({WEEKDAYS[d.weekday()]})" for d in dates)
    pool = PhotoPool(_v(policy["max_embed_bytes"]))                                           # 段階39 A-6: 同じ写真は 1 回だけ埋め込む
    plist = parks(facts, policy)
    ans = None
    if answer:                                                   # 段階39 A-7: 答えの結論と順位をそのまま使う(答えで外した公園はおすすめに出さない)
        ans = parse_answer(answer, [c["name"] for c in plist], policy)
        if ans["ranked"]:
            byname = {c["name"]: c for c in plist}
            plist = [byname[n] for n in ans["ranked"]]
    body = [f"<h1>{say(t['title'].format(dates=dtxt))}</h1>"]
    if ans and ans["conclusion"]:
        body.append(f'<p class="lead">{say(ans["conclusion"])}</p>')
    elif plist:                                                  # 結論(順位の先頭の公園の名前)を先頭に
        body.append(f'<p class="lead">{say(t["conclusion"].format(dates=dtxt, names=t["conclusion_sep"].join(c["name"] for c in plist[: _v(policy["conclusion_max"])])))}</p>')
    if facts.get("origin"):
        body.append(f'<p class="meta">{say(t["origin"].format(origin=facts["origin"]))}</p>')
    body.append(f'<p class="note">{say(t["photo_note"])}</p>')
    shown = {}
    old_years = _v(policy["old_record_years"])
    rare_max = _v(policy["rare_max_count"])
    rare_lift = _v(policy["rare_max_lift"])
    avoid = list(ans["avoid"]) if ans else []
    recent_names = {b["name"] for c in plist for b in c["park_birds"] if b.get("kind") == "recent"}      # 今季の記録がある鳥は、どの公園でも『記録が少ない鳥』にしない
    for i, c in enumerate(plist):
        head = f"{CIRCLED[i] if i < len(CIRCLED) else str(i + 1) + '.'} {c['name']}" + (f"({c['city']})" if c.get("city") else "")
        body.append(f"<section><h2>{say(head)}</h2>")
        pf = []
        cur = c.get("latest_dated") or c.get("current")         # 日付のある最新の記録(なければ今の状態)
        if cur and cur.get("state_date") and _years_ago(cur["state_date"], dates) >= old_years:      # 10 年以上前の記録は根拠にしない(避ける場所の注意に回す)
            avoid.append(t["avoid_old"].format(name=c["name"], year=cur["state_date"][:4]))
            cur = None
        if cur:
            when = _md(cur["state_date"]) if cur.get("state_date") else None
            if when and cur.get("recent") is False:              # 最近ではない記録は「以前の記録」として年を付ける
                pf.append(say(t["older"].format(text=cur["state_raw"], publisher=cur.get("publisher") or "", year=cur["state_date"][:4], md=when)))
            else:
                pf.append(say(t["recent"].format(text=cur["state_raw"], publisher=cur.get("publisher") or "", md=when) if when else
                              t["recent_nodate"].format(text=cur["state_raw"], publisher=cur.get("publisher") or "")))
        for e in c.get("closed_on") or []:
            if e.get("line"):
                pf.append(say(e["line"]))
        if c.get("hours") and c["hours"].get("text"):
            pf.append(say(t["hours"].format(text=c["hours"]["text"])))
        pg = next((p for p in c.get("pages") or [] if safe_url(p.get("url"))), None)
        if pg:
            lines.append(pg["url"])
            pf.append(esc(t["park_link"]) + link(pg["url"], pg.get("publisher") or urlsplit(pg["url"]).hostname))
        if pf:
            body.append('<ul class="park-facts">' + "".join(f"<li>{x}</li>" for x in pf) + "</ul>")
        cards, nophoto, rare = [], [], []
        for b in c["park_birds"]:
            if b.get("kind") != "recent" and b["name"] not in recent_names and b.get("count") is not None and b["count"] < rare_max and (b.get("lift") is None or b["lift"] < rare_lift):     # まれな種（記録が少なく、この時期らしくもない）はおすすめの鳥に入れない
                rare.append(b["name"])
                continue
            got = photo_for(b)
            img = pool.tag(got[0], got[1], b["name"]) if got else None
            if got and img is None:                              # 容量の上限（約 2MB）を超える新しい写真は載せず、名前だけの行に回す
                got = None
            if got:
                meta, data = got
                commons = meta.get("source") == commons_source_id
                credit = (f'<p class="credit">{esc(t["credit"].format(author=short_author(meta, author_re), license=meta["license"]))} '
                          f'{link(meta.get("photo_page"), t["photo_link_commons"] if commons else t["photo_link"])}</p>')
            else:                                                # 写真が取れなかった種は枠を出さず、名前だけの行に回す(イラストにもしない)
                nophoto.append(b["name"])
                shown.setdefault(c["name"], []).append((b["name"], False))
                continue
            when = b.get("period") or (_md(b["date"]) if b.get("date") else "")
            src = t["source"].format(kind=b["kind_label"], when=when, publisher=b.get("publisher") or "") if when else \
                t["source_nodate"].format(kind=b["kind_label"], publisher=b.get("publisher") or "")
            cards.append(f'<li class="photo">{img}<h3>{say(b["name"])}</h3><p class="why">{say(b["why"])}</p><p class="src">{say(src)}</p>{credit}</li>')
            shown.setdefault(c["name"], []).append((b["name"], bool(got)))
        body.append('<ul class="photos">' + "".join(cards) + "</ul>")
        if nophoto:
            body.append(f'<p class="note">{say(t["nophoto_names"].format(names=t["names_sep"].join(nophoto)))}</p>')
        if rare:
            body.append(f'<p class="note">{say(t["rare_names"].format(names=t["names_sep"].join(rare)))}</p>')
        body.append("</section>")
    if avoid:
        body.append(f'<h2>{say(t["avoid_heading"])}</h2><ul class="park-facts">' + "".join(f"<li>{say(m)}</li>" for m in avoid) + "</ul>")
    if ans and ans["confidence"]:
        body.append(f'<h2>{say(t["confidence_heading"])}</h2><ul class="park-facts">' + "".join(f"<li>{say(m)}</li>" for m in ans["confidence"]) + "</ul>")
    if care:
        body.append(f'<h2>{say(t["care_heading"])}</h2><ul class="park-facts">' + "".join(f"<li>{say(m)}</li>" for m in care) + "</ul>")
    body.append(f'<p class="note">{say(t["footer"])}</p>')
    page = ("<!DOCTYPE html>\n<html lang=\"ja\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f'<meta http-equiv="Content-Security-Policy" content="{esc(policy["csp"])}">\n'
            f"<title>{esc(t['title'].format(dates=dtxt))}</title>\n<style>{CSS}\n{pool.css()}</style>\n</head>\n<body>\n<main>\n"
            + "\n".join(body) + "\n</main>\n</body>\n</html>\n")
    return page, lines, shown
