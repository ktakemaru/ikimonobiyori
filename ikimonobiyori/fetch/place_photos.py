"""場所の代表写真を、Wikidata の代表画像(P18)と Wikimedia Commons から探して取る(2026-12-17 本人の決定)。

- 順番: (1) Wikidata で場所の項目を探し、台帳の座標か都県で同じ場所と確かめる → 代表画像(P18)→ (2) その項目の Commons のカテゴリ(P373)→
  (3) 台帳の座標のまわりの位置検索 → どれも無ければ写真なし。確かめられない項目は使わない(取り違えを避ける)。
- 問い合わせを減らすため、名前の問い合わせは、日本語版ウィキペディアの記事名(50 件ずつ)で先に引き、見つからない場所だけ名前の検索をする。
- ライセンス・作者・形式・ホストの判定は commons_photos.usable(種の写真と同じ: CC0・パブリックドメイン・CC BY・CC BY-SA だけ)。
- 通信は呼び出し側(tools/place_photos.py)が許可・上限・間隔を確かめたあとだけ。1 件ずつ順に。429 は Retry-After(無ければ方針の秒数)待って
  同じ要求を送り直す。続けてだめなら Throttled(その場所を飛ばす)。ほかの非 200・通信エラーはそこで止める(LiveError)。値は data/photos/policy.yaml。"""
import json
import re
import time
from datetime import datetime, timezone
from http import HTTPStatus
from urllib.parse import urlencode

from . import ParseError
from .commons_photos import _strip_tags, parse_imageinfo, usable
from .live import LiveError, _header, parse_retry_after

SITE, LANG = "jawiki", "ja"
P_IMAGE, P_CATEGORY, P_COORD, P_IN = "P18", "P373", "P625", "P131"
DATE_RE = re.compile(r"(?:1[89]|20)\d\d(?:-\d\d(?:-\d\d)?)?")


class Throttled(Exception):
    """429 が続いたので、この要求をあきらめた(場所を飛ばす)。"""


class StopThrottled(LiveError):
    """429 であきらめた要求が続いたので、通信をやめる(取れた分は残す)。"""


def _error_code(body):
    """MediaWiki の API のエラーの応答({"error": {"code": …}})の code。エラーでなければ None。"""
    if not body.lstrip().startswith('{"error"'):
        return None
    try:
        return str((json.loads(body).get("error") or {}).get("code"))
    except (ValueError, AttributeError):
        return None


class Client:
    """1 件ずつ送る入口。429 の待ちと送り直しをここで扱う。"""

    def __init__(self, http_get, http_bytes, net, *, sleep=time.sleep, now=None):
        self.http_get, self.http_bytes, self.net, self.sleep = http_get, http_bytes, net, sleep
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.throttled, self.waited, self.gave_up = 0, [], 0

    def _send(self, fetch, *args):
        waits = list(self.net["throttle_waits_s"]["value"])
        for k in range(len(waits) + 1):
            try:
                status, body, headers = fetch(*args)
            except OSError as ex:
                raise LiveError(f"通信エラー({type(ex).__name__})") from ex
            busy = status == HTTPStatus.OK and isinstance(body, str) and _error_code(body) in self.net["busy_codes"]      # 200 のまま混雑を知らせる応答
            if status == HTTPStatus.OK and not busy:
                self.gave_up = 0
                return body
            if status != HTTPStatus.TOO_MANY_REQUESTS and not busy:
                raise LiveError(f"HTTP {int(status)}")
            self.throttled += 1
            if k == len(waits):
                break
            ra = parse_retry_after(_header(headers, "retry-after"), self.now())
            wait = waits[k] if ra is None else max(ra, 1)
            if wait > self.net["throttle_max_wait_s"]["value"]:
                break
            self.waited.append(wait)
            self.sleep(wait)
        self.gave_up += 1
        if self.gave_up >= self.net["throttle_stop_after"]["value"]:
            raise StopThrottled("HTTP 429 が続いたため、通信をやめた")
        raise Throttled

    def json(self, url):
        body = self._send(self.http_get, url)
        code = _error_code(body)
        if code:
            raise ParseError(f"応答がエラー: {code}")
        try:
            return json.loads(body)
        except ValueError as ex:
            raise ParseError(f"JSON でない: {ex}") from ex

    def image(self, url, max_bytes):
        return self._send(self.http_bytes, url, max_bytes)


def chunks(xs, n):
    xs = list(xs)
    return [xs[i:i + n] for i in range(0, len(xs), n)]


# ---- Wikidata ----

def titles_url(titles, cm):
    q = {"action": "wbgetentities", "sites": SITE, "titles": "|".join(titles), "props": "claims|labels|aliases|descriptions|sitelinks",
         "sitefilter": SITE, "languages": LANG, "format": "json"}
    return cm["wikidata_api"] + "?" + urlencode(q)


def ids_url(qids, cm, props="claims|labels|aliases|descriptions|sitelinks"):
    q = {"action": "wbgetentities", "ids": "|".join(qids), "props": props, "sitefilter": SITE, "languages": LANG, "format": "json"}
    return cm["wikidata_api"] + "?" + urlencode(q)


def search_url(name, cm, limit):
    q = {"action": "wbsearchentities", "search": name, "language": LANG, "uselang": LANG, "type": "item", "limit": limit, "format": "json"}
    return cm["wikidata_api"] + "?" + urlencode(q)


def parse_search(doc, cm):
    rows = doc.get("search") if isinstance(doc, dict) else None
    if not isinstance(rows, list):
        raise ParseError("search がない")
    out = [r.get("id") for r in rows if isinstance(r, dict)]
    if not all(isinstance(q, str) and re.fullmatch(cm["qid_pattern"], q) for q in out):
        raise ParseError("項目の id の形が想定と違う")
    return out


def _values(ent, prop):
    out = []
    for c in (ent.get("claims") or {}).get(prop) or []:
        v = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if v is not None and c.get("rank") != "deprecated":
            out.append((0 if c.get("rank") == "preferred" else 1, v))
    return [v for _r, v in sorted(out, key=lambda x: x[0])]


def parse_entities(doc):
    """wbgetentities → [{"qid", "names", "title", "description", "coord", "image", "category", "in"}](応答の順。無い項目は入らない)。"""
    ents = doc.get("entities") if isinstance(doc, dict) else None
    if not isinstance(ents, dict):
        raise ParseError("entities がない")
    out = []
    for ent in ents.values():
        if not isinstance(ent, dict):
            raise ParseError("項目が辞書でない")
        if "missing" in ent:
            continue
        label = ((ent.get("labels") or {}).get(LANG) or {}).get("value")
        title = ((ent.get("sitelinks") or {}).get(SITE) or {}).get("title")
        al = [a.get("value") for a in (ent.get("aliases") or {}).get(LANG) or [] if isinstance(a, dict)]
        pts = [(float(v["latitude"]), float(v["longitude"])) for v in _values(ent, P_COORD)
               if isinstance(v, dict) and isinstance(v.get("latitude"), (int, float)) and isinstance(v.get("longitude"), (int, float))]
        text = lambda p: next((v for v in _values(ent, p) if isinstance(v, str)), None)      # noqa: E731
        out.append({"qid": ent.get("id"), "names": [x for x in [label, title, *al] if isinstance(x, str)], "label": label, "title": title,
                    "description": ((ent.get("descriptions") or {}).get(LANG) or {}).get("value"), "coord": pts[0] if pts else None,
                    "image": text(P_IMAGE), "category": text(P_CATEGORY),
                    "in": [v["id"] for v in _values(ent, P_IN) if isinstance(v, dict) and isinstance(v.get("id"), str)]})
    return out


# ---- Commons ----

_II = {"prop": "imageinfo", "iiprop": "url|mime|size|extmetadata"}


def files_url(files, cm, width):
    q = {"action": "query", "titles": "|".join(cm["file_prefix"] + f for f in files), **_II, "iiurlwidth": width, "format": "json",
         "formatversion": cm["formatversion"]}
    return cm["commons_api"] + "?" + urlencode(q)


def category_url(category, cm, width, limit):
    q = {"action": "query", "generator": "categorymembers", "gcmtitle": "Category:" + category, "gcmtype": "file", "gcmlimit": limit, **_II,
         "iiurlwidth": width, "format": "json", "formatversion": cm["formatversion"]}
    return cm["commons_api"] + "?" + urlencode(q)


def geo_url(lat, lon, cm, width, radius, limit):
    q = {"action": "query", "generator": "geosearch", "ggscoord": f"{lat}|{lon}", "ggsradius": radius, "ggslimit": limit, "ggsnamespace": cm["file_namespace"],
         **_II, "iiurlwidth": width, "format": "json", "formatversion": cm["formatversion"]}
    return cm["commons_api"] + "?" + urlencode(q)


def norm_file(name):
    """Commons のファイル名の表記をそろえる(下線 = 空白、先頭は大文字)。"""
    n = " ".join(str(name).replace("_", " ").split())
    return n[:1].upper() + n[1:]


def parse_files(doc, cm):
    """imageinfo の応答(複数)→ [{"file", "info"(parse_imageinfo の形), "width", "height", "taken"}]。1 件も無い応答(query なし)は空。"""
    if not isinstance(doc, dict) or "error" in doc:
        raise ParseError("Commons の応答がエラー")
    pages = (doc.get("query") or {}).get("pages")
    if pages is None:
        return []
    if not isinstance(pages, list):
        raise ParseError("query.pages の形が想定と違う")
    out = []
    for p in pages:
        title = p.get("title") if isinstance(p, dict) else None
        if not isinstance(title, str):
            raise ParseError("ファイル名がない")
        ii = (p.get("imageinfo") or [{}])[0]
        dt = ((ii.get("extmetadata") or {}).get("DateTimeOriginal") or {}).get("value")
        m = DATE_RE.search(_strip_tags(dt)) if isinstance(dt, str) else None
        out.append({"file": norm_file(title[len(cm["file_prefix"]):] if title.startswith(cm["file_prefix"]) else title),
                    "info": parse_imageinfo({"query": {"pages": [p]}}), "width": ii.get("width"), "height": ii.get("height"), "taken": m.group(0) if m else None})
    return out


def photo_of(row, source, cm, pick):
    """imageinfo の 1 件 → (写真の情報, None) か (None, 使わない理由)。"""
    ok, why = usable(row["info"], cm)
    if not ok:
        return None, why
    if not isinstance(row["width"], int) or row["width"] < pick["min_width"]["value"]:
        return None, "写真が小さい"
    text = " ".join([row["file"], row["info"]["categories"], row["info"]["description"]])
    if re.search(pick["deny_re"], row["file"] if source == "wikidata_p18" else text):
        return None, "地図・図・絵などの語がある"
    return {"file": row["file"], "source": source, "author": ok["author"], "license": ok["license"], "taken": row["taken"], "page": ok["page"],
            "image_url": ok["image_url"]}, None


def choose(rows, source, names, cm, pick):
    """カテゴリ・位置検索の候補から 1 枚: 使えるもののうち、場所の名前がファイル名・説明にあるもの → 横長のもの → 応答の順。
    → (写真の情報 か None, 場所の名前がファイル名・説明にあるか)。"""
    best = []
    lo, hi = pick["landscape_min"]["value"], pick["landscape_max"]["value"]
    for i, r in enumerate(rows):
        ph, _why = photo_of(r, source, cm, pick)
        if ph:
            ratio = r["width"] / r["height"] if r.get("height") else 0
            named = any(n in r["file"] or n in r["info"]["description"] for n in names)
            best.append((0 if named else 1, 0 if lo <= ratio <= hi else 1, i, ph))
    if not best:
        return None, False
    top = min(best, key=lambda x: x[:-1])
    return top[-1], top[0] == 0


# ---- 探す ----

def find(places, client, *, cm, pol, same_place, has_budget=lambda: True):
    """places: [{"spot_id", "name", "names", "queries"(Wikidata で探す名前。先の名前から), "prefecture", "point"(距離の確かめに使える座標 か None), "geo"}]。
    same_place(place, 項目, 行政区画の文 [str]) → None(同じ場所)か、違うと判断した理由。
    → ({spot_id: {"wikidata", "commons_category", "photo", "coord", "note"}}, 飛ばした {spot_id: 理由})。途中で止まったら LiveError(この組の結果は残さない。組の大きさは呼び出し側が決める)。"""
    net, pick, width = pol["net"], pol["pick"], pol["fetch_width"]["value"]
    n = net["batch"]["value"]
    skipped, ents, cands = {}, {}, {p["spot_id"]: [] for p in places}

    def read(url, who):
        """1 回の問い合わせ。429 であきらめたら、その場所(who)を飛ばして None。"""
        try:
            return client.json(url)
        except Throttled:
            for p in who:
                skipped[p["spot_id"]] = "429"
            return None
    for part in chunks(dict.fromkeys(q for p in places for q in p["queries"]), n):      # 記事名で引く(50 件ずつ)
        who = [p for p in places if set(p["queries"]) & set(part)]
        doc = read(titles_url(part, cm), who)
        for e in parse_entities(doc) if doc else []:
            ents[e["qid"]] = e
            for p in who:
                if e["title"] in p["queries"]:
                    cands[p["spot_id"]].append(e["qid"])
    region = {}

    def load_regions(qids):
        for part in chunks([q for q in dict.fromkeys(qids) if q not in region], n):
            for e in parse_entities(client.json(ids_url(part, cm, "labels|descriptions"))):
                region[e["qid"]] = " ".join(x for x in (e["label"], e["description"]) if x)

    def confirm(todo):
        """候補の項目を、同じ場所かどうか確かめる → {spot_id: 項目}。"""
        want = [e_in for p in todo for q in cands[p["spot_id"]] if q in ents and not p.get("point") for e_in in ents[q]["in"]]
        load_regions(want)
        out = {}
        for p in todo:
            for q in dict.fromkeys(cands[p["spot_id"]]):
                e = ents.get(q)
                if e and any(x in e["names"] for x in p["queries"]) and same_place(p, e, [region.get(r, "") for r in e["in"]]) is None:
                    if p["spot_id"] not in out or (e["image"] and not out[p["spot_id"]]["image"]):
                        out[p["spot_id"]] = e
        return out
    todo = [p for p in places if p["spot_id"] not in skipped]
    hit = confirm(todo)
    rest = [p for p in todo if p["spot_id"] not in hit]
    for p in rest:                                                     # 記事名で見つからない場所だけ、名前の検索(上位 3 件)
        if not has_budget():
            skipped[p["spot_id"]] = "上限"
            continue
        doc = read(search_url(p["queries"][-1], cm, net["search_limit"]["value"]), [p])
        cands[p["spot_id"]] = parse_search(doc, cm) if doc else []
    for part in chunks([q for q in dict.fromkeys(q for p in rest for q in cands[p["spot_id"]]) if q not in ents], n):
        for e in parse_entities(client.json(ids_url(part, cm))):
            ents[e["qid"]] = e
    hit.update(confirm([p for p in rest if p["spot_id"] not in skipped]))
    files, notes = {}, {}
    for part in chunks(list(dict.fromkeys(norm_file(e["image"]) for e in hit.values() if e["image"])), n):
        for r in parse_files(client.json(files_url(part, cm, width)), cm):
            files[r["file"]] = r
    out = {}
    for p in places:
        sid = p["spot_id"]
        if sid in skipped:
            continue
        e, photo = hit.get(sid), None
        if e and e["image"]:
            r = files.get(norm_file(e["image"]))
            photo, why = photo_of(r, "wikidata_p18", cm, pick) if r else (None, "ファイルの情報がない")
            if why:
                notes[sid] = f"代表画像は使わない({why})"
        try:
            if photo is None and e and e["category"] and has_budget():
                photo, _named = choose(parse_files(client.json(category_url(e["category"], cm, width, net["category_limit"]["value"])), cm), "commons_category",
                                       p["queries"], cm, pick)
            if photo is None and p.get("geo") and has_budget():
                photo, named = choose(parse_files(client.json(geo_url(*p["geo"], cm, width, net["geo_radius_m"]["value"], net["geo_limit"]["value"])), cm),
                                      "commons_geosearch", p["queries"], cm, pick)
                if photo and not named:
                    notes[sid] = (notes[sid] + "。" if sid in notes else "") + pick["nearby_note"]
        except Throttled:
            skipped[sid] = "429"
            continue
        if photo is None and not has_budget():
            skipped[sid] = "上限"
            continue
        out[sid] = {"wikidata": e["qid"] if e else None, "commons_category": e["category"] if e else None, "coord": e["coord"] if e else None,
                    "photo": photo, "note": notes.get(sid, "")}
    return out, skipped
