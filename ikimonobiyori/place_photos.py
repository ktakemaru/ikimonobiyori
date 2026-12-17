"""場所の代表写真(2026-12-17 本人の決定): 写真の情報と、承認した写真を読む。通信は、ページを作るとき(page_image)だけ。

- 写真の情報: data/photos/place_photos.yaml(場所ごとに 1 件。同じ場所のほかの ID は also)。出すのは status: approved だけ。
  candidates=True(見本だけ)のときは candidate も出し、印(policy の candidate_mark)を付ける。
- 読む順番: ① リポジトリの写真(data/photos/places・species)→ ② PC のキャッシュ(IKIMONOBIYORI_DATA_DIR の下)→ ③ 通信(通信してよいときだけ)。
  ① で足りるときは通信しない。通信できない環境で ① に無い写真は「写真なし」(エラーにしない)。
- ここは読むだけ(リポジトリのファイルを書くのは tools/place_photos.py)。値と語は data/photos/policy.yaml。"""
import base64
import json
import re
from http import HTTPStatus
from pathlib import Path

from . import yamlcache
from .paths import CATALOG_DIR, DATA_FILES_DIR, data_path

PHOTOS_DIR = DATA_FILES_DIR / "photos"
BIRD_SUBJECTS = {"birds", "wintering_birds"}
BIRD_THEMES = {"野鳥", "冬鳥"}
OUT_SCHEMA = "ikimono-place-photo-cards/1"


def policy():
    return yamlcache.load(PHOTOS_DIR / "policy.yaml")


def base_name(name):
    return re.split(r"[(（]", name or "")[0].strip()


def rows(path=None):
    """写真の情報の一覧。ファイルが無ければ空。"""
    p = Path(path) if path else PHOTOS_DIR / policy()["data_file"]
    return (yamlcache.load(p) or {}).get("places") or [] if p.is_file() else []


# ---- 名所の台帳 → 場所ごとの一覧(写真を探す対象) ----

def _table():
    """名所の台帳の全部の件 [{id, name, names, prefecture, city, point, precision, bird, mountain}](見本・引退した件を除く)。"""
    from . import guide, observations
    out = []
    for f in sorted(Path(CATALOG_DIR).glob("*.yaml")):
        for e in (yamlcache.load(f) or {}).get("entries") or []:
            if e.get("example") or e.get("status") == "retired":
                continue
            t = e.get("tags") or {}
            out.append({"id": e["id"], "name": e["name"], "names": [], "prefecture": t.get("prefecture"), "city": t.get("city"), "point": e.get("point"),
                        "precision": e.get("location_precision"), "bird": bool(BIRD_SUBJECTS & set(e.get("subjects") or [])), "mountain": bool(e.get("site_ref"))})
    for s in (yamlcache.load(observations.SPOTS_PATH) or {}).get("spots") or []:
        out.append({"id": s["id"], "name": s["name"], "names": list(s.get("aliases") or []), "prefecture": s.get("prefecture"), "city": s.get("city"),
                    "point": s.get("point"), "precision": None, "bird": s.get("subject") in BIRD_SUBJECTS, "mountain": bool(s.get("mountain_site_ref"))})
    for e in (yamlcache.load(guide.CATALOG_PATH) or {}).get("entries") or []:
        if e.get("scope") == "place":
            out.append({"id": e["id"], "name": e["name"], "names": [], "prefecture": e.get("prefecture"), "city": e.get("municipality"), "point": None,
                        "precision": None, "bird": e.get("theme") in BIRD_THEMES, "mountain": False})
    return out


def places():
    """台帳の件を場所ごとにまとめる(名前の括弧の前と都県が同じ件は 1 か所。括弧の中が違うだけの件ばかりなら別の場所)。
    → [{spot_id, also, name, names, queries(Wikidata で探す名前), prefecture, city, point, bird, wide, geo}]。point は距離の確かめに使える座標(粗く丸めた座標は入れない)。"""
    pol = policy()
    m = pol["match"]
    from . import guide_brief
    ranges = {(r["name"], r["prefecture"]): r.get("bird_range") for r in guide_brief.cfg()["concierge_fields"].get("bird_points") or []}
    groups = {}
    for r in _table():
        groups.setdefault((base_name(r["name"]), r["prefecture"]), []).append(r)
    split = {}
    for (b, pref), rs in groups.items():
        full = {r["name"] for r in rs}
        if len(full) > 1 and b not in full:                           # 「箱根(芦ノ湖)」と「箱根(湯本)」
            for r in rs:
                split.setdefault((r["name"], pref), []).append(r)
        else:
            split[(b, pref)] = rs
    birds = {k[0] for k, rs in split.items() if any(r["bird"] for r in rs)}
    out = []
    for (b, pref), rs in split.items():
        base = base_name(b)
        fine = [r["point"] for r in rs if r["point"] and r["precision"] not in m["coarse_precisions"]]
        pt = next(({"lat": p["lat"], "lon": p["lon"]} for p in fine), None)
        known = ranges.get((b, pref))
        names = list(dict.fromkeys([base] + [base_name(n) for r in rs for n in r["names"]]))
        more = [x for n in names for x in (n.split()[-1], re.sub(pol["query_suffix_re"], "", n.split()[-1]))]
        out.append({"queries": list(dict.fromkeys(names + more)), "spot_id": rs[0]["id"], "also": [r["id"] for r in rs[1:]], "name": rs[0]["name"], "names": names, "prefecture": pref,
                    "city": next((r["city"] for r in rs if r["city"]), None), "point": pt, "bird": base in birds,
                    "wide": any(r["mountain"] for r in rs) or base.endswith(tuple(m["wide_words"])),
                    "geo": (pt["lat"], pt["lon"]) if pt else (known["lat"], known["lon"]) if known else None})
    return out


def same_place(place, ent, regions):
    """Wikidata の項目が台帳の場所と同じか。同じなら None、違う・確かめられないなら理由。"""
    from . import catalog
    m, cat = policy()["match"], yamlcache.load(CATALOG_DIR / "policy.yaml")
    R = cat["range_limit"]["earth_radius_km"]
    if not ent["coord"]:
        return "項目に座標がない"
    if place.get("point"):
        km = catalog.distance_km(place["point"]["lat"], place["point"]["lon"], *ent["coord"], R)
        return None if km <= m["wide_km" if place["wide"] else "near_km"]["value"] else "台帳の座標から遠い"
    tokyo = next(o for o in cat["range_limit"]["origins"] if o["name"] == "東京")
    if catalog.distance_km(tokyo["lat"], tokyo["lon"], *ent["coord"], R) > m["max_from_tokyo_km"]["value"]:
        return "東京駅から遠い"
    if not place.get("prefecture") or place["prefecture"] not in " ".join([ent.get("description") or "", *regions]):
        return "都県が合わない"
    return None


# ---- 読む ----

def usable_row(r, candidates=False):
    return bool(r.get("photo")) and (r.get("status") == "approved" or (candidates and r.get("status") == "candidate"))


def find_row(ref=None, name=None, prefecture=None, candidates=False, table=None):
    """場所の ID(ikimonobiyori:<id> も可)か名前で、出してよい写真の情報 1 件。名前で 2 か所以上に当たるときは None(推測しない)。"""
    table = rows() if table is None else table
    if ref:
        i = str(ref).split(":", 1)[-1]
        hit = [r for r in table if i == r["spot_id"] or i in (r.get("also") or [])]
        if hit:
            return hit[0] if usable_row(hit[0], candidates) else None
    if not name:
        return None
    for key in (lambda r: r["name"] == name or name in (r.get("names") or []), lambda r: base_name(r["name"]) == base_name(name)):
        hit = [r for r in table if key(r) and (not prefecture or r.get("prefecture") in (None, prefecture))]
        if hit:
            return hit[0] if len(hit) == 1 and usable_row(hit[0], candidates) else None
    return None


def cache_dir(env=None):
    return data_path(policy()["cache_dir"], env)


def _first(paths):
    return next((p for p in paths if p.is_file()), None)


def _types():
    return {ext: kind for kind, ext in policy()["extensions"].items()}


def repo_file(kind, key, root=None):
    """リポジトリの写真のファイル(kind: places・species)。無ければ None。"""
    pol = policy()
    d = Path(root or PHOTOS_DIR) / pol[f"{kind}_dir"]
    return _first([d / f"{key}.{e}" for e in pol["extensions"].values()])


def cache_file(key, width, env=None):
    return _first([cache_dir(env) / f"{key}_{width}.{e}" for e in policy()["extensions"].values()])


def _read(p):
    return {"image_type": _types()[p.suffix[1:]]}, p.read_bytes()


def place_image(row, env=None, root=None, fetch=None):
    """→ (メタデータ, バイト列) か None。fetch(url, 上限) → バイト列 か None を渡したときだけ、承認した写真を通信で補う。"""
    pol = policy()
    sid, ph = row["spot_id"], row["photo"]
    widths = [pol[k]["value"] for k in ("photo_width", "page_fetch_width")]
    p = (repo_file("places", sid, root) if row["status"] == "approved" else None) or _first([f for f in (cache_file(sid, w, env) for w in widths) if f])
    if p is None and fetch is not None and row["status"] == "approved":
        from . import guide
        from .fetch.inat_photos import check_image
        url = re.sub(r"/\d+px-", f"/{widths[-1]}px-", ph["image_url"])
        data = fetch(url, pol["max_image_bytes"]["value"])
        kind = check_image(data, {**guide.load_policy()["photos"], "max_image_bytes": pol["max_image_bytes"]})[0] if data else None
        if kind:
            p = cache_dir(env) / f"{sid}_{widths[-1]}.{pol['extensions'][kind]}"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
    if p is None:
        return None
    meta, data = _read(p)
    return {**meta, "author": ph["author"], "license": ph["license"], "photo_page": ph["page"], "place": row["name"],
            "candidate": row["status"] != "approved"}, data


def species_table(root=None):
    """リポジトリの種のアイコンの情報 {taxon_id: {name, attribution, license, photo_page, source}}。"""
    p = Path(root or PHOTOS_DIR) / policy()["species_dir"] / "index.yaml"
    return {int(r["taxon_id"]): r for r in (yamlcache.load(p) or {}).get("species") or []} if p.is_file() else {}


def species_icon(taxon_id, env=None, root=None):
    """種のアイコン → (メタデータ(種の写真の記録と同じ形), バイト列) か None。通信しない。"""
    r = species_table(root).get(int(taxon_id))
    p = repo_file("species", int(taxon_id), root) if r else None
    if p:
        meta, data = _read(p)
        return {**r, **meta}, data
    p = cache_file(f"icon-{int(taxon_id)}", policy()["icon_px"]["value"], env)
    if p:
        from . import guide_photos
        got = guide_photos.load_photo(taxon_id, env) if env else guide_photos.load_photo(taxon_id)
        if got and p.stat().st_mtime >= guide_photos._meta_path(taxon_id, env).stat().st_mtime:      # 元の写真を替えたあとの古いアイコンは使わない
            meta, data = _read(p)
            return {**got[0], **meta}, data
    return None


def page_fetcher(env=None):
    """ページを作るときの写真の取得(承認した写真だけ。承認B)→ fetch(url, 上限)。許可されない環境は None。通信の失敗は None(写真なしで続ける)。"""
    from . import __version__, netbudget
    from .config import load_config
    from .fetch.live import LiveError, SessionGetter
    if netbudget.refusal(env):
        return None
    net, live = policy()["net"], load_config()["live"]
    t = live["request_timeout"]
    g = SessionGetter(user_agent=net["user_agent"].format(version=__version__), connect_s=t["connect_s"], read_s=t["read_s"])
    b = netbudget.Budget("place_photos", live["allowed_hosts_by_subject"]["guide_photos_commons"], net["max_requests_per_run"]["value"],
                         net["min_interval_s"]["value"], env=env)
    get = b(g.get_bytes)

    def fetch(url, max_bytes):
        try:
            status, data, _h = get(url, max_bytes)
        except (OSError, LiveError):
            return None
        finally:
            g.close()
        return data if status == HTTPStatus.OK else None
    return fetch


def cards(refs, candidates=False, env=None, root=None, table=None):
    """ビヨリコンシェルの地図のカード用(通信しない)。refs: [(場所の ID か None, 名前)] →
    {"schema", "cards": [{"ref", "name", "photo": {data_uri, author, license, page, mark}}]}。写真の無い場所は入れない。"""
    from .photo_pool import MIME
    pol, out = policy(), []
    for ref, name in refs:
        r = find_row(ref, name, candidates=candidates, table=table)
        got = place_image(r, env, root) if r else None
        if got:
            m, data = got
            out.append({"ref": ref, "name": name, "photo": {
                "data_uri": f"data:{MIME[m['image_type']]};base64,{base64.b64encode(data).decode('ascii')}", "author": m["author"], "license": m["license"],
                "page": m["photo_page"], "mark": pol["candidate_mark"] if m["candidate"] else None}})
    return {"schema": OUT_SCHEMA, "cards": out}


def cards_cmd(a):
    """guide place-photos --place "<ID>|<名前>" … --json [--include-candidate-photos]"""
    refs = []
    for x in a.place:
        ref, sep, name = x.partition("|")
        refs.append((ref or None, name) if sep else (None, x))
    print(json.dumps(cards(refs, candidates=a.include_candidate_photos), ensure_ascii=False))
    return 0
