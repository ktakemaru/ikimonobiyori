"""質問から取り出す出発地(段階57 第8部)。座標の表は data/ask/origins.yaml と data/guide/places.yaml(どちらも Wikidata で確認した値)。通信しない。

- 取り出し: 「大宮から」「新宿発」。指定がなければ既定(東京 = 東京駅。2026-12-07 の本人の決定。以前は横浜)。
- 引き継ぎ: 直前の質問の追質問のときだけ。新しい質問で指定がなければ既定に戻す。どの場合も、使った出発地を 1 文で答えに書く。
- 表にない出発地は、Wikidata で確かめて ask origin --add で手元のキャッシュ(IKIMONOBIYORI_DATA_DIR の下)に足す。確かめられなければ既定の距離で選ぶ。"""
import json
import re
from pathlib import Path


from . import yamlcache
from .paths import DATA_FILES_DIR, data_path

ORIGINS_PATH = DATA_FILES_DIR / "ask" / "origins.yaml"
PLACES_PATH = DATA_FILES_DIR / "guide" / "places.yaml"
CACHE = "ask/origins_cache.json"
_doc, _places = None, None
# ask brief --origin で受けた「緯度,経度」の出発地(2026-12-01 返事 9 イ)。名前 → {name, lat, lon, prefecture: None}。
# 実行の中だけ(手元のキャッシュに書かない)。ほかのコマンドの --origin(guide・sources・observations)は今までどおり表の名前だけ。
_ARG_COORDS = {}
COORDS_RE = re.compile(r"^(-?\d{1,3}(?:\.\d+)?)[,、](-?\d{1,3}(?:\.\d+)?)$")


def load():
    global _doc
    if _doc is None:
        _doc = yamlcache.load(ORIGINS_PATH)
    return _doc


def places():
    global _places
    if _places is None:
        _places = {p["municipality"]: p for p in (yamlcache.load(PLACES_PATH) or {}).get("places") or []}
    return _places


def _cache(env=None):
    try:
        return json.loads(Path(data_path(CACHE, env)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def add_to_cache(name, lat, lon, qid, prefecture=None, env=None):
    """Wikidata で確かめた出発地を手元に足す(リポジトリの外)。"""
    c = _cache(env)
    c[name] = {"name": name, "lat": float(lat), "lon": float(lon), "qid": qid, "prefecture": prefecture}
    p = Path(data_path(CACHE, env))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
    return c[name]


def lookup(name, env=None):
    """出発地の名前 → {name, lat, lon, prefecture} か None(推測しない)。
    ask brief --origin で受けた「緯度,経度」(2026-12-01 返事 9 イ)は、その実行の中だけ引ける(_ARG_COORDS。保存しない)。"""
    if not name:
        return None
    if name in _ARG_COORDS:
        return _ARG_COORDS[name]
    for o in load()["origins"]:
        if name == o["name"] or name in (o.get("aliases") or []):
            return o
    p = places()
    for key in (name, name + "市", name + "区", re.sub(r"駅$", "", name) + "市", re.sub(r"駅$", "", name) + "区"):
        if key in p:
            r = p[key]
            return {"name": re.sub(r"[市区]$", "", key) if len(key) > 2 else key, "lat": r["lat"], "lon": r["lon"], "prefecture": r.get("prefecture"), "qid": r.get("qid")}
    return _cache(env).get(name) or _policy_origin(name)


def _policy_origin(name):
    """名所カタログの方針の起点(range_limit.origins)。表・市区町村の代表点・手元のキャッシュに無いときだけ(東京 = 東京駅。
    市区町村の代表点の無い「東京」を既定にしたため。2026-12-14 指示書 第2部)。横浜は市の代表点で引けるので、今までどおりそちら。"""
    pol = yamlcache.load(DATA_FILES_DIR / "catalog" / "policy.yaml")
    for o in ((pol or {}).get("range_limit") or {}).get("origins") or []:
        if o.get("name") == name:
            return {"name": o["name"], "lat": o["lat"], "lon": o["lon"], "prefecture": o.get("prefecture"), "qid": None}
    return None


def municipal_point(city):
    """名所の市区町村の代表点(座標のない名所の距離に使う)。「相模原市緑区」は市で引く。"""
    if not city:
        return None
    p = places()
    r = p.get(city)
    if not r:
        m = re.match(r"^(.+?市)", city)
        r = p.get(m.group(1)) if m else None
    if not r:
        o = lookup(city)
        return {"lat": o["lat"], "lon": o["lon"]} if o else None
    return {"lat": r["lat"], "lon": r["lon"]}


# 出発地の言い方(2026-12-14 指示書 §1-2。「横浜駅から」のように本人が出発地を言う)。
# 「○○から」「○○発」に加えて「○○出発」「○○を出発」「○○スタート」と、前に置く「出発地は○○」。
# 足した言い方は、出発地の表で引ける名前のときだけ出発地とみなす(表に無い語を「位置を特定できません」にしない)。
_TAIL = r"\s*(?:駅)?\s*(?:から|発|を?出発(?!地)|スタート)"
_MORE_TAIL_RE = re.compile(r"([一-龠ァ-ヶーa-zA-Z]{1,12}?)(?:駅)?(?:を?出発(?!地)|スタート)")
_HEAD_RE = re.compile(r"出発地[はを]?[:：]?\s*([一-龠ァ-ヶーa-zA-Z]{1,12})")


def is_origin_at(question, start, end):
    """質問の文の start〜end の語が、出発地として挙げた語か(「○○から」「○○出発」「出発地は○○」など)。
    地域・山・エリアの語から出発地を除くのに使う(answer_run・guide_brief)。"""
    q = question or ""
    return bool(re.match(_TAIL, q[end:]) or re.search(r"出発地[はを]?[:：]?\s*$", q[:start]))


def mentions_as_origin(question, word):
    """語 word を、質問の文のどこかで出発地として挙げているか。"""
    q = question or ""
    return any(is_origin_at(q, m.start(), m.end()) for m in re.finditer(re.escape(word), q)) if word else False


def _known(w):
    return w in ("横浜", "東京") or lookup(w) is not None


def extract(question):
    """質問の文 → 出発地の語(「大宮から」→ 大宮)。なければ None。"""
    stop = set(load()["stop_words"])
    for rx in (_HEAD_RE, _MORE_TAIL_RE):
        for m in rx.finditer(question or ""):
            w = re.sub(r"駅$", "", m.group(1))
            # 前に続く語が「今週末」「明日」など(stop_words)のときだけ、後ろの部分を取る(「今週末横浜駅出発」→ 横浜)。
            # 「羽田空港出発」の「港」・「新横浜駅出発」の「横浜」のような、語の一部は取らない(推測しない)
            for i in range(len(w)):
                if (i == 0 or w[:i] in stop) and w[i:] not in stop and _known(w[i:]):
                    return w[i:]
    for m in re.finditer(r"([一-龠ぁ-んァ-ヶーa-zA-Z]{1,12}?)(?:駅)?(?:から|(?<!出)発)(?![ぁ-ん]*(?:した|する))", question or ""):
        w = m.group(1)
        w = re.sub(r"^.*[はのをにでとがも]", "", w) or w
        if w not in stop:
            return w
    return None


def default_name():
    return load()["default"]


def is_default_table(name, policy_origins=("横浜", "東京")):
    return name in policy_origins


def coords(text):
    """「緯度,経度」の文字(空白を除く。「、」も「,」として読む)→ {name, lat, lon, prefecture: None} か None。
    name は渡された数字の書き方のまま(コンシェルが渡す名前と同じにするため)。都道府県は推し量らない(None)。"""
    m = COORDS_RE.match(re.sub(r"\s+", "", text or ""))
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return {"name": f"{m.group(1)},{m.group(2)}", "lat": lat, "lon": lon, "prefecture": None, "qid": None}


def from_argument(name, env=None):
    """引数で渡された出発地(ask brief --origin。2026-12-01)→ 表の名前か None(表に無い名前は推測しない)。
    語彙は質問の文から取り出すときと同じ(横浜・東京・data/ask/origins.yaml・data/guide/places.yaml・手元のキャッシュ)。
    「緯度,経度」も受ける(返事 9 イ): その実行の中だけ lookup で引けるようにして、その名前を返す。"""
    if not name:
        return None
    # 「東京駅」「横浜駅」も同じ名前(ヤマビヨリ・ホシビヨリの地図の出発地の名前は「東京駅」。2026-12-14 指示書 §1-3)
    if re.sub(r"駅$", "", name) in ("横浜", "東京"):
        return re.sub(r"駅$", "", name)
    c = coords(name)
    if c:
        _ARG_COORDS[c["name"]] = c
        return c["name"]
    row = lookup(name, env)
    return row["name"] if row else None


def argument_or_none(name, env=None):
    """引数の出発地のうち、既定(東京。2026-12-14 から。以前は横浜)と同じものは省いたのと同じに扱う(返事 3 イ)→ 引数か None。表に無い名前はそのまま返す(choose がエラーにする)。"""
    if name and from_argument(name, env) == default_name():
        return None
    return name or None


def choose(question=None, follow_up=False, last_origin=None, env=None, arg=None):
    """使う出発地と、答えに書く 1 文。→ {origin, line, source: argument / question / follow_up / default / unknown}。
    追質問のときだけ前の出発地を引き継ぐ。新しい質問で指定がなければ既定に戻す。
    arg(ask brief --origin。2026-12-01): 引数の出発地を、質問の文の出発地より先に使う(source: argument)。表に無い名前は ValueError(推測しない)。"""
    L = load()["lines"]
    dflt = default_name()
    if arg:
        name = from_argument(arg, env)
        if name is None:
            raise ValueError(f"出発地「{arg}」は出発地の表にありません")
        return {"origin": name, "line": L["named"].format(origin=name), "source": "argument"}
    name = extract(question)
    known = {"横浜", "東京"}
    if name:
        row = lookup(name, env) if name not in known else {"name": name}
        if row:
            return {"origin": row["name"], "line": L["named"].format(origin=row["name"]), "source": "question"}
        return {"origin": dflt, "line": L["unknown"].format(name=name, origin=dflt), "source": "unknown", "asked": name}
    if follow_up and last_origin:
        return {"origin": last_origin, "line": L["follow_up"].format(origin=last_origin), "source": "follow_up"}
    return {"origin": dflt, "line": L["default"].format(origin=dflt), "source": "default"}


def line_for(origin, wide=False):
    """facts に載せる 1 文(使った出発地)。wide: 「遠くても」の質問(段階74。範囲全体から選んだ文)。"""
    return load()["lines"]["wide" if wide else "named"].format(origin=origin)
