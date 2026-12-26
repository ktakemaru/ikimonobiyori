"""イキモノレーダー(指示書 biyori-page-unify-instructions-20261219 の 2-3)。

おすすめページの最初の文のすぐ後に置く、ページの中の SVG の地図(iframe を使わない。雲は出さない)。
- マークの絵と大きさは、コンシェルの週末レーダーの生きもののマークと同じ(biyori-concierge の concierge/map.py の MARKS、
  concierge/map_html.py の R_TIER: すすめた場所 10・生きものの候補 5.5)。大きいマーク = 上の段(今年の裏づけ)、小さいマーク = 下の段(例年の目安)。
- ボタン: 全部・花・紅葉・野鳥のうち、マークのある種類だけ(種類が 1 つなら出さない)。マークを押すと、名前・今の様子(か「例年の目安」)・種が出る。
- ページの中のスクリプトだけ(外のファイル・通信なし)。外から来た文字(名前・様子・種)はすべて html.escape して data- 属性に入れ、
  スクリプトは textContent で出す(HTML として読まない)。
- 陸地の形: data/map/land.json(Natural Earth。パブリックドメイン。出どころは data/map/README.md)。"""
import json
import math
import unicodedata
from html import escape

from .paths import DATA_FILES_DIR

W, H = 380, 300                      # 図の大きさ(枠の内側に場所を入れる)
PAD_PX = 18                          # 枠の内側の余白(マークの半径より大きく)
MIN_SPAN_DEG = 0.6                   # 場所が近いときも、これより狭くしない(経度の幅)
ASPECT = 111.0 / 90.4                # 緯度 1 度の長さ ÷ 経度 1 度の長さ(コンシェルの地図と同じ)
R_BIG, R_SMALL = 10, 5.5             # コンシェルの R_TIER[1]・R_TIER[3]
HIT_R = 11                           # 小さいマークの当たりの丸(押しやすさ。コンシェルと同じ)
SEA, LAND, COAST = "#D6E8F5", "#F4F1E6", "#8F8C7E"

MARKS = {                            # concierge/map.py の MARKS と同じ絵(半径 12 の絵を、大きさに合わせて縮める)
    "autumn_leaves": ('<circle r="12" fill="#FFFFFF" stroke="#5F5E5A" stroke-width="1"/>'
                      '<polygon points="0.0,3.5 -6.4,1.1 -3.5,-0.9 -6.5,-5.5 -1.5,-3.3 0.0,-9.5 1.5,-3.3 6.5,-5.5 3.5,-0.9 6.4,1.1" fill="#D9482B"/>'
                      '<line x1="0" y1="3.5" x2="0" y2="9" stroke="#8A3A1F" stroke-width="1.2" stroke-linecap="round"/>'),
    "flowers": ('<circle r="12" fill="#FFFFFF" stroke="#5F5E5A" stroke-width="1"/>'
                '<circle cx="0.0" cy="-4.6" r="3.2" fill="#E77FA3"/><circle cx="4.4" cy="-1.4" r="3.2" fill="#E77FA3"/>'
                '<circle cx="2.7" cy="3.7" r="3.2" fill="#E77FA3"/><circle cx="-2.7" cy="3.7" r="3.2" fill="#E77FA3"/>'
                '<circle cx="-4.4" cy="-1.4" r="3.2" fill="#E77FA3"/><circle r="2.4" fill="#F2C230"/>'),
    "birds": ('<circle r="12" fill="#FFFFFF" stroke="#5F5E5A" stroke-width="1"/>'
              '<polygon points="5.5,0 10,-3 8.5,2.5" fill="#6B7F99"/>'
              '<ellipse cx="0.5" cy="1.5" rx="6" ry="4" fill="#6B7F99"/>'
              '<circle cx="-4.5" cy="-3" r="2.8" fill="#6B7F99"/>'
              '<ellipse cx="1.5" cy="1" rx="3.5" ry="2" fill="#9DB0C7"/>'
              '<polygon points="-7,-3.6 -10,-2.7 -7,-1.8" fill="#EF9F27"/>'
              '<circle cx="-5.2" cy="-3.5" r="0.7" fill="#FFFFFF"/>'),
    # 参加できるイベント(2026-12-23 本人の決定): カレンダー。コンシェルの週末レーダーにも同じ絵を置く
    "events": ('<circle r="12" fill="#FFFFFF" stroke="#5F5E5A" stroke-width="1"/>'
               '<rect x="-6.5" y="-5.5" width="13" height="12" rx="1.5" fill="#FFFFFF" stroke="#2E6FB7" stroke-width="1.4"/>'
               '<rect x="-6.5" y="-5.5" width="13" height="4" rx="1.5" fill="#2E6FB7"/>'
               '<line x1="-3" y1="-7.5" x2="-3" y2="-4" stroke="#2E6FB7" stroke-width="1.4" stroke-linecap="round"/>'
               '<line x1="3" y1="-7.5" x2="3" y2="-4" stroke="#2E6FB7" stroke-width="1.4" stroke-linecap="round"/>'
               '<circle cx="0" cy="2.5" r="2.2" fill="#EF9F27"/>'),
    "origin": '<circle r="6" fill="#FFFFFF" stroke="#2C2C2A" stroke-width="1.5"/><circle r="2.2" fill="#2C2C2A"/>',
}
BUTTONS = (("all", "全部"), ("flowers", "花"), ("autumn_leaves", "紅葉"), ("birds", "野鳥"))
EVENT_BUTTON = ("events", "イベント")          # イベントのマークがあるときだけ出す
# レーダーの見える決まった文の一覧(2026-12-20 指示書 biyori-auto 第2部の A)。数字を含む見える文は、ここにある文だけ通す。
# {…} は場所・出発地の名前だけが入る所(名前は記録の名前と同じものだけ数字の確かめから外す)。文を足すときはここに書く。
FIXED = {
    "title": "イキモノレーダー",
    "hint": "マークを押すと、名前と今の様子(か例年の目安)と種が出ます。",
    "origin": "◎ は出発地({origin})。",
    "legend": "大きいマークは今年の裏づけがある場所、小さいマークは例年の目安の場所。位置は目安です(野鳥の場所はおおよその位置)。海岸線: Natural Earth。",
    "missing": "地図に出せない場所: {names}",
    "events": "カレンダーのマークは参加できるイベント(位置は市区町村の代表点)。",
    "button_events": EVENT_BUTTON[1],
    **{"button_" + k: t for k, t in BUTTONS},
}

CSS = """
.radar { background: var(--card); border: 1px solid var(--line); border-radius: 0.5rem; padding: 0.6rem; margin: 0.6rem 0 0.9rem; max-width: 420px; }
.radar .radar-title { font-weight: bold; margin: 0 0 0.3rem; }
.radar svg { display: block; width: 100%; height: auto; border-radius: 0.3rem; }
.radar .mk { cursor: pointer; }
.radar .mk:focus { outline: 2px solid #2F7D4F; }
.radar .rb { display: flex; gap: 0.4rem; margin: 0.4rem 0; }
.radar .rb button { font: inherit; font-size: 0.85rem; padding: 0.15rem 0.7rem; border: 1px solid var(--line); border-radius: 1rem; background: #fff; cursor: pointer; }
.radar .rb button[aria-pressed="true"] { background: #2F7D4F; color: #fff; border-color: #2F7D4F; }
.radar .rb button[hidden] { display: none; }
.radar .ri { min-height: 2.6em; font-size: 0.9rem; margin: 0.2rem 0; }
.radar .rs { font-size: 0.75rem; color: var(--muted); margin: 0.2rem 0 0; }
"""

SCRIPT = ("(function(){var R=document.getElementById('ikimono-radar');if(!R)return;var info=R.querySelector('.ri');"
          "function show(g){var d=g.dataset;info.textContent='';var b=document.createElement('b');b.textContent=d.n;info.appendChild(b);"
          "info.appendChild(document.createTextNode(' '+d.s));if(d.p){info.appendChild(document.createElement('br'));"
          "info.appendChild(document.createTextNode(d.p));}}"
          "Array.prototype.forEach.call(R.querySelectorAll('.mk'),function(g){g.addEventListener('click',function(){show(g);});"
          "g.addEventListener('keydown',function(e){if(e.key==='Enter'||e.key===' '){e.preventDefault();show(g);}});});"
          "Array.prototype.forEach.call(R.querySelectorAll('button[data-f]'),function(b){b.addEventListener('click',function(){var f=b.getAttribute('data-f');"
          "Array.prototype.forEach.call(R.querySelectorAll('button[data-f]'),function(x){x.setAttribute('aria-pressed',x===b?'true':'false');});"
          "Array.prototype.forEach.call(R.querySelectorAll('.mk'),function(g){g.style.display=(f==='all'||g.getAttribute('data-k')===f)?'':'none';});});});})();")


def load_land():
    try:
        return json.loads((DATA_FILES_DIR / "map" / "land.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"rings": []}


class Frame:
    """経度・緯度 → 図の位置。場所と出発地が全部入るように、縦横の比を保って広げる。"""

    def __init__(self, pts):
        lats = [p[0] for p in pts]
        lons = [p[1] for p in pts]
        a, b = min(lons), max(lons)
        s, n = min(lats), max(lats)
        if b - a < MIN_SPAN_DEG:
            c = (a + b) / 2
            a, b = c - MIN_SPAN_DEG / 2, c + MIN_SPAN_DEG / 2
        iw, ih = W - 2 * PAD_PX, H - 2 * PAD_PX
        self.k = min(iw / (b - a), ih / max((n - s) * ASPECT, 1e-6))
        cx, cy = (a + b) / 2, (s + n) / 2
        self.lon0 = cx - W / (2 * self.k)
        self.lat0 = cy + H / (2 * self.k * ASPECT)

    def xy(self, lat, lon):
        return (lon - self.lon0) * self.k, (self.lat0 - lat) * self.k * ASPECT


# ---- 名前とマークの置き場所(2026-12-26 指示書 biyori-next 第2部 1) ----
LABEL_PX = 11                        # 名前の文字の大きさ
LABEL_GAP = 3                        # マークと名前の間
MARK_GAP = 16                        # 重なったマークは、中心をこれだけ離す(大きいマークの半径 10・当たりの丸 11 で、両方が見えて押せる)
MAX_SHIFT = 9                        # ずらす幅の上限(図の幅 380 のうち。「位置は目安」の文の範囲)
ORIGIN_R = 7


def text_width(s):
    """名前の幅の見積もり(全角は文字の大きさ、半角は 0.62 倍)。"""
    return sum(LABEL_PX * (1.0 if unicodedata.east_asian_width(ch) in "WFA" else 0.62) for ch in s or "")


def _hit(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _disc(x, y, r):
    return (x - r, y - r, x + r, y + r)


def spread(points, radii):
    """ほぼ同じ位置のマークを少しずらす → 新しい位置。どのマークも元の位置から MAX_SHIFT より動かさず、図の外に出さない。"""
    pos = [list(p) for p in points]
    for _ in range(60):
        moved = False
        for i in range(len(pos)):
            for j in range(i + 1, len(pos)):
                need = MARK_GAP * (radii[i] + radii[j]) / (2 * R_BIG)
                dx, dy = pos[j][0] - pos[i][0], pos[j][1] - pos[i][1]
                d = math.hypot(dx, dy)
                if d >= need - 0.05:
                    continue
                ux, uy = (dx / d, dy / d) if d > 0.01 else (1.0, 0.0)      # ちょうど同じ位置なら左右に
                k = (need - d) / 2
                for n, s in ((i, -1), (j, 1)):
                    pos[n][0] += s * ux * k
                    pos[n][1] += s * uy * k
                moved = True
        for n, (x0, y0) in enumerate(points):
            dx, dy = pos[n][0] - x0, pos[n][1] - y0
            d = math.hypot(dx, dy)
            if d > MAX_SHIFT:
                pos[n] = [x0 + dx * MAX_SHIFT / d, y0 + dy * MAX_SHIFT / d]
            pos[n] = [min(max(pos[n][0], radii[n] + 1), W - radii[n] - 1), min(max(pos[n][1], radii[n] + 1), H - radii[n] - 1)]
        if not moved:
            break
    return [tuple(p) for p in pos]


LABEL_CUT = (10, 8, 6)               # 長い行事の名前が置けないとき、地図の文字だけをこの字数+「…」に切る(押したときの名前は全部出る。2026-12-27)


def short_names(name):
    """地図の文字に使う名前の候補: 全部 → 短く切ったもの。"""
    return [name] + [name[:n].rstrip() + "…" for n in LABEL_CUT if len(name) > n + 1]


def place_labels(marks, origin_xy=None):
    """marks: [{x, y, r, name(名前を書くマークだけ。ほかは None)}] → [(dx, dy, anchor) か None(どこにも置けない)]。
    右 → 左 → 上 → 下の順に、ほかの名前・マーク・出発地・図の端に当たらない所へ置く。種類で絞り込んでも位置は変えないので、絞り込んだあとも重ならない。"""
    solid = [_disc(m["x"], m["y"], m["r"] + 1) for m in marks] + ([_disc(origin_xy[0], origin_xy[1], ORIGIN_R)] if origin_xy else [])
    out, used = [None] * len(marks), []
    for i, m in enumerate(marks):
        if not m.get("name"):
            continue
        w, r = text_width(m["name"]), m["r"] + LABEL_GAP
        up, down = LABEL_PX * 0.88, LABEL_PX * 0.22                   # 文字の上と下の広がり(基準の線から)
        for dx, dy, anchor in ((r, 4, "start"), (-r, 4, "end"), (0, -r - down, "middle"), (0, r + up, "middle")):
            x, y = m["x"] + dx, m["y"] + dy
            x0 = x if anchor == "start" else x - w if anchor == "end" else x - w / 2
            box = (x0 - 1, y - up - 1, x0 + w + 1, y + down + 1)
            if box[0] < 1 or box[1] < 1 or box[2] > W - 1 or box[3] > H - 1 or any(_hit(box, b) for b in used) \
                    or any(_hit(box, b) for k, b in enumerate(solid) if k != i):
                continue
            used.append(box)
            out[i] = (dx, dy, anchor)
            break
    return out


def _land_svg(fr, land):
    out = []
    for ring in land.get("rings") or []:
        pts = [fr.xy(lat, lon) for lon, lat in ring]
        if not pts:
            continue
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        if max(xs) < 0 or min(xs) > W or max(ys) < 0 or min(ys) > H:
            continue
        out.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z")
    if not out:
        return ""
    return f'<path d="{" ".join(out)}" fill="{LAND}" stroke="{COAST}" stroke-width="0.8" stroke-linejoin="round"/>'


def _mark(kind, r):
    return f'<g transform="scale({r / 12.0:.3f})">{MARKS[kind]}</g>'


def build(places, origin=None, land=None):
    """places: [{name, subject, tier(this_year・typical), lat, lon, state, species}] → (HTML の文字列, 地図に出せなかった名前)。
    場所が 1 つも置けなければ ("", 名前)。文字はすべてここで escape する。"""
    land = load_land() if land is None else land
    ok = [p for p in places if p.get("lat") is not None and p.get("lon") is not None and p.get("subject") in MARKS]
    missing = [p["name"] for p in places if p not in ok]
    if not ok:
        return "", missing
    pts = [(p["lat"], p["lon"]) for p in ok] + ([(origin["lat"], origin["lon"])] if origin and origin.get("lat") is not None else [])
    fr = Frame(pts)
    svg = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="イキモノレーダー(場所の地図)" xmlns="http://www.w3.org/2000/svg">',
           f'<rect width="{W}" height="{H}" fill="{SEA}"/>', _land_svg(fr, land)]
    if origin and origin.get("lat") is not None:
        x, y = fr.xy(origin["lat"], origin["lon"])
        svg.append(f'<g transform="translate({x:.1f},{y:.1f})">{MARKS["origin"]}</g>')
    order = sorted(ok, key=lambda p: p.get("tier") == "this_year")      # 大きいマークを上に描く
    radii = [R_BIG if p.get("tier") == "this_year" else R_SMALL for p in order]
    spots = spread([fr.xy(p["lat"], p["lon"]) for p in order], radii)
    rows = [{"x": x, "y": y, "r": r, "name": p["name"] if r == R_BIG else None} for p, (x, y), r in zip(order, spots, radii)]
    oxy = fr.xy(origin["lat"], origin["lon"]) if origin and origin.get("lat") is not None else None
    labels = place_labels(rows, oxy)
    for i, p in enumerate(order):                                        # 名前の置けなかった行事だけ、短く切って置き直す(ほかの場所の名前は動かさない)
        if labels[i] or not rows[i]["name"] or p["subject"] != "events":
            continue
        for s in short_names(p["name"])[1:]:
            got = place_labels([*({**m, "name": m["name"] if labels[k] or k == i else None} for k, m in enumerate(rows[:i])), {**rows[i], "name": s},
                                *({**m, "name": m["name"] if labels[k + i + 1] else None} for k, m in enumerate(rows[i + 1:]))], oxy)
            if got[i] and all(got[k] == labels[k] for k in range(len(rows)) if k != i):
                rows[i]["name"], labels = s, got
                break
    for p, (x, y), r, at, row in zip(order, spots, radii, labels, rows):
        key = p.get("key") or p.get("place_id")                     # 場所 id(無ければ「name:候補の名前」。2026-12-20 第2部。確かめの C が引く)
        pid = f'data-id="{escape(key, quote=True)}" ' if key else ""
        attrs = (f'class="mk" data-k="{escape(p["subject"], quote=True)}" {pid}data-n="{escape(p["name"], quote=True)}" '
                 f'data-s="{escape(p.get("state") or "", quote=True)}" data-p="{escape(p.get("species") or "", quote=True)}" '
                 f'tabindex="0" role="button" aria-label="{escape(p["name"], quote=True)}"')
        label = (f'<text x="{at[0]:g}" y="{at[1]:g}" text-anchor="{at[2]}" font-size="{LABEL_PX}" fill="#2C2C2A" stroke="#FFFFFF" stroke-width="3" paint-order="stroke">'
                 f'{escape(row["name"])}</text>') if at else ""
        svg.append(f'<g {attrs} transform="translate({x:.1f},{y:.1f})"><circle r="{HIT_R}" fill="transparent"/>{_mark(p["subject"], r)}{label}</g>')
    svg.append("</svg>")
    kinds = {p["subject"] for p in ok}                                   # 2026-12-26: マークの無い種類のボタンは hidden(画面にも読み上げにも出ない)。種類が 1 つなら列ごと出さない
    buttons = "".join(f'<button type="button" data-f="{k}" aria-pressed="{"true" if k == "all" else "false"}"{"" if k == "all" or k in kinds else " hidden"}>{escape(t)}</button>'
                      for k, t in BUTTONS + ((EVENT_BUTTON,) if "events" in kinds else ())) if len(kinds) > 1 else ""
    org = FIXED["origin"].format(origin=escape(origin["name"])) if origin and origin.get("lat") is not None and origin.get("name") else ""
    parts = ['<div class="radar" id="ikimono-radar">', f'<p class="radar-title">{FIXED["title"]}</p>', "".join(svg),
             *([f'<div class="rb" role="group" aria-label="表示する種類">{buttons}</div>'] if buttons else []),
             f'<p class="ri" aria-live="polite">{FIXED["hint"]}</p>',
             f'<p class="rs">{org}{FIXED["legend"]}</p>']
    if any(p["subject"] == "events" for p in ok):
        parts.append(f'<p class="rs">{FIXED["events"]}</p>')
    if missing:
        parts.append(f'<p class="rs">{FIXED["missing"].format(names=escape("・".join(missing)))}</p>')
    parts += [f"<script>{SCRIPT}</script>", "</div>"]
    return "\n".join(parts), missing


# ---- 2026-12-20 指示書 biyori-auto 第2部: レーダーの数字を出どころの種類ごとに確かめる(コンシェルの concierge/map_check.py と同じ考え方) ----
# ページの HTML に書いてあることは信じず、資料(page_tiers.radar_sources)・この一覧(FIXED)から作り直して突き合わせる。
# A 決まった文: 見える文の数字は FIXED の文だけ。 C 場所ごとの事実: マークの押したときの文(data-s・data-p)の数字は、
# そのマーク(場所 id)の記録にある値だけ(ほかの場所の記録やページのほかの文にあっても通さない)。B(写真のクレジット)は guide_answer_page.check_page。
import html as _H  # noqa: E402
import re as _re  # noqa: E402
from decimal import Decimal, InvalidOperation  # noqa: E402

NUM_RE = _re.compile(r"\d+(?:[.:]\d+)?")
_MARK_RE = _re.compile(r'<g class="mk" ([^>]*)>')
_ATTR_RE = _re.compile(r'([\w-]+)="([^"]*)"')
_TEXT_RE = _re.compile(r">([^<]+)<")
START = '<div class="radar" id="ikimono-radar">'


def _norm(tok):
    """数のかたまりをそろえる(「07」→「7」、「1.30」→「1.3」)。"""
    if ":" in tok:
        h, m = tok.split(":", 1)
        return f"{int(h)}:{m}"
    try:
        return format(Decimal(tok).normalize(), "f")
    except InvalidOperation:
        return tok


def nums(text):
    return [(m.group(0), _norm(m.group(0))) for m in NUM_RE.finditer(text or "")]


def part_of(page_html):
    """ページの HTML → レーダーの部分(スクリプトの前まで)か None。"""
    i = (page_html or "").find(START)
    if i < 0:
        return None
    j = page_html.find("<script>", i)
    return page_html[i: j if j > 0 else len(page_html)]


def _skeletons():
    out = {_re.sub(r"\{\w+\}", "", t) for t in FIXED.values()}
    return out | {_re.sub(r"\{\w+\}", "", FIXED["origin"] + FIXED["legend"])}     # 出発地と凡例は 1 つの段落


def check(page_html, sources):
    """→ [エラー {kind, label, number, where, place?}]。sources: page_tiers.radar_sources(資料) の {mark_key: [文]}。
    レーダーが無いページは []。"""
    from .page_tiers import mark_key
    part = part_of(page_html)
    if part is None:
        return []
    errs = []
    marks = [dict((k, _H.unescape(v)) for k, v in _ATTR_RE.findall(m.group(1))) for m in _MARK_RE.finditer(part)]
    texts = [_H.unescape(t).strip() for t in _TEXT_RE.findall(part)]
    pre = FIXED["missing"].split("{")[0]
    missing = {n for t in texts if t.startswith(pre) for n in t[len(pre):].split("・")}          # 地図に出せない場所の名前
    names = sorted({m.get("data-n") or "" for m in marks} | missing | set(_re.findall(r"出発地\((.*?)\)", _H.unescape(part))),
                   key=len, reverse=True)
    skel = _skeletons()
    seen = set()
    for text in texts:                                                   # A: 見える文
        if not text or not NUM_RE.search(text):
            continue
        rest = text
        for n in names:
            if n:
                rest = rest.replace(n, "")
        if text.endswith("…") and any(text in short_names(n) for n in names if n):
            continue                                                     # 短く切った行事の名前(2026-12-27)
        if not NUM_RE.search(rest):
            continue                                                     # 数字は名前の中だけ
        if rest in skel:
            continue
        for raw, _n in nums(rest):
            if (raw, text) not in seen:
                seen.add((raw, text))
                errs.append({"kind": "A", "label": "A 決まった文", "number": raw, "where": text[:80]})
    for m in marks:                                                      # C: マークごとの事実
        key = m.get("data-id") or mark_key(None, m.get("data-n"))
        allowed = {n for s in (sources or {}).get(key) or [] for _r, n in nums(s)}
        for attr in ("data-s", "data-p"):
            for raw, n in nums(m.get(attr)):
                if n not in allowed:
                    errs.append({"kind": "C", "label": "C 場所ごとの事実", "number": raw, "where": (m.get(attr) or "")[:80],
                                 "place": m.get("data-n")})
    return errs
