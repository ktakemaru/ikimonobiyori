"""場所の代表写真の保守(2026-12-17 本人の決定)。リポジトリの ikimonobiyori/data/photos/ を書くのは、このコマンドだけ。

使い方(リポジトリの直下で):
    python -X utf8 tools/place_photos.py list                                 対象の場所の数(通信しない)
    python -X utf8 tools/place_photos.py fetch --live --max-requests 120 --limit 50     候補を探して情報と画像のキャッシュを足す
    python -X utf8 tools/place_photos.py fetch --live --max-requests 5 --refresh <spot_id>   その場所だけ取り直す
    python -X utf8 tools/place_photos.py icons --name ウメ                    手元の種の写真から 96px のアイコンを作る(通信しない)
    python -X utf8 tools/place_photos.py publish [--apply-review review.csv]  承認した写真をリポジトリに写す(通信しない。--live なら足りない写真だけ取る)

- fetch は BIYORI_ALLOW_LIVE=1 が要る。1 件ずつ・間隔・上限・許可ホストは ikimonobiyori.netbudget が守る。情報のある場所は問い合わせ直さない。
- 縮小は Windows の標準の機能(System.Drawing)で行う(外部ライブラリを足さない)。Windows でなければ縮小だけ止まって知らせる。
- 値は ikimonobiyori/data/photos/policy.yaml。"""
import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from ikimonobiyori import guide, guide_photos, livegate, netbudget  # noqa: E402
from ikimonobiyori import place_photos as PP  # noqa: E402

HEAD = ("# 場所の代表写真の情報(tools/place_photos.py が書く)。status: candidate = 候補(答えに出さない) / approved = 承認 / rejected = 却下。\n"
        "# 写真は Wikimedia Commons(作者・ライセンスは 1 件ごと)。wikidata_coord は参考(CC0。野鳥の名所は小数 1 桁)で、名所の台帳の座標ではない。\n")
SHRINK = r"""
param([string]$list)
Add-Type -AssemblyName System.Drawing
$jobs = Get-Content -Raw -Encoding UTF8 -LiteralPath $list | ConvertFrom-Json
$enc = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
foreach ($j in $jobs) {
  $src = [System.Drawing.Image]::FromFile($j.src)
  try {
    $base = if ($j.side -eq 'short') { [Math]::Min($src.Width, $src.Height) } else { $src.Width }
    $k = [Math]::Min(1.0, $j.px / $base)
    $w = [Math]::Max(1, [int][Math]::Round($src.Width * $k)); $h = [Math]::Max(1, [int][Math]::Round($src.Height * $k))
    $bmp = New-Object System.Drawing.Bitmap($w, $h, [System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.Clear([System.Drawing.Color]::White)
    $g.InterpolationMode = 'HighQualityBicubic'; $g.PixelOffsetMode = 'HighQuality'; $g.SmoothingMode = 'HighQuality'
    $g.DrawImage($src, (New-Object System.Drawing.Rectangle(0, 0, $w, $h)))
    $p = New-Object System.Drawing.Imaging.EncoderParameters(1)
    $p.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter([System.Drawing.Imaging.Encoder]::Quality, [long]$j.quality)
    $bmp.Save($j.dst, $enc, $p)
    $g.Dispose(); $bmp.Dispose()
  } finally { $src.Dispose() }
}
"""


class ToolError(RuntimeError):
    pass


def shrink(jobs):
    """[(元, 先, px, "width" か "short")] を JPEG に縮める(1 回の子プロセスでまとめて)。拡大はしない。"""
    if not jobs:
        return
    if os.name != "nt":
        raise ToolError("写真の縮小は Windows でだけできます(System.Drawing)")
    q = PP.policy()["jpeg_quality"]["value"]
    with tempfile.TemporaryDirectory() as d:
        ps, ls = Path(d) / "shrink.ps1", Path(d) / "jobs.json"
        ps.write_text(SHRINK, encoding="utf-8-sig")
        ls.write_text(json.dumps([{"src": str(s), "dst": str(t), "px": px, "side": side, "quality": q} for s, t, px, side in jobs], ensure_ascii=False), encoding="utf-8")
        for _s, t, _px, _side in jobs:
            Path(t).parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps), str(ls)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    miss = [str(t) for _s, t, _px, _side in jobs if not Path(t).is_file()]
    if r.returncode or miss:
        raise ToolError(f"縮小に失敗しました({len(miss)} 枚): {r.stderr.strip()[:300]}")


def save_rows(rows, root=None):
    pol = PP.policy()
    p = Path(root or PP.PHOTOS_DIR) / pol["data_file"]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(HEAD + yaml.safe_dump({"schema": pol["data_schema"], "places": rows}, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8", newline="\n")


def row_of(place, got, today):
    m = PP.policy()["match"]
    c = got["coord"]
    nd = m["bird_decimals" if place["bird"] else "other_decimals"]["value"]
    ph = got["photo"]
    return {"spot_id": place["spot_id"], "also": place["also"], "name": place["name"], "names": place["names"], "prefecture": place["prefecture"],
            "wikidata": got["wikidata"], "commons_category": got["commons_category"], "photo": dict(ph) if ph else None,
            "status": "candidate" if ph else None, "checked": today, "wikidata_coord": [round(c[0], nd), round(c[1], nd)] if c else None, "note": got["note"]}


def fetch(places, rows, http_get, http_bytes, *, save, sleep=None, left=lambda: 1, env=None, today=None, log=print):
    """places を方針の大きさの組に分けて探し、組ごとに情報と画像を残す。→ 数え。"""
    from ikimonobiyori.fetch import ParseError
    from ikimonobiyori.fetch import place_photos as FP
    from ikimonobiyori.fetch.inat_photos import check_image
    from ikimonobiyori.fetch.live import LiveError
    pol, gp = PP.policy(), guide.load_policy()["photos"]
    kw = {"sleep": sleep} if sleep else {}
    cl = FP.Client(http_get, http_bytes, pol["net"], **kw)
    rep = {"places": 0, "by_source": {}, "no_photo": 0, "not_confirmed": 0, "skipped": {}, "images": 0, "stopped": None}
    for part in FP.chunks(places, pol["net"]["batch"]["value"]):
        try:
            found, skipped = FP.find(part, cl, cm=gp["commons"], pol=pol, same_place=PP.same_place, has_budget=lambda: left() > 0)
        except (LiveError, ParseError) as ex:
            rep["stopped"] = str(ex)
            break
        rep["skipped"].update(skipped)
        by = {p["spot_id"]: p for p in part}
        for sid, got in found.items():
            r = row_of(by[sid], got, (today or date.today()).isoformat())
            rows[:] = [x for x in rows if x["spot_id"] != sid] + [r]
            rep["places"] += 1
            rep["not_confirmed"] += got["wikidata"] is None
            src = got["photo"]["source"] if got["photo"] else None
            rep["by_source"][src] = rep["by_source"].get(src, 0) + 1
        save(rows)
        try:
            images([r for r in rows if r["spot_id"] in found], cl, pol, gp, check_image, rep, env, left)
        except LiveError as ex:
            rep["stopped"] = f"画像: {ex}"
            break
    rep["throttled"], rep["waited_s"] = cl.throttled, sum(cl.waited)
    shrink_places(rows, env)
    return rep


def images(rows, cl, pol, gp, check_image, rep, env, left):
    """写真の実体をキャッシュに置く(あれば取らない)。"""
    from ikimonobiyori.fetch.place_photos import Throttled
    w = pol["fetch_width"]["value"]
    for r in rows:
        if not r["photo"] or PP.cache_file(r["spot_id"], w, env) or left() <= 0:
            continue
        try:
            data = cl.image(r["photo"]["image_url"], pol["max_image_bytes"]["value"])
        except Throttled:
            rep["skipped"][r["spot_id"]] = "画像 429"
            continue
        kind, why = check_image(data, {**gp, "max_image_bytes": pol["max_image_bytes"]})
        if not kind:
            rep["skipped"][r["spot_id"]] = f"画像 {why}"
            continue
        p = PP.cache_dir(env) / f"{r['spot_id']}_{w}.{pol['extensions'][kind]}"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        rep["images"] += 1


def shrink_places(rows, env=None, run=shrink):
    """キャッシュの大きい写真から、ページ用の幅の写真を作る(あれば作らない)。"""
    pol = PP.policy()
    big, w = pol["fetch_width"]["value"], pol["photo_width"]["value"]
    jobs = []
    for r in rows:
        src = PP.cache_file(r["spot_id"], big, env) if r["photo"] else None
        dst = PP.cache_dir(env) / f"{r['spot_id']}_{w}.jpg"
        if src and (not dst.is_file() or dst.stat().st_mtime < src.stat().st_mtime):
            jobs.append((src, dst, w, "width"))
    run(jobs)
    return len(jobs)


def make_icons(taxon_ids, env=None, run=shrink):
    """手元の種の写真(guide_photos のキャッシュ)から、アイコンを作る。→ 写真の無い種の id。"""
    px = PP.policy()["icon_px"]["value"]
    jobs, none = [], []
    for t in dict.fromkeys(int(x) for x in taxon_ids):
        got = guide_photos.load_photo(t, env) if env else guide_photos.load_photo(t)
        if not got:
            none.append(t)
            continue
        if PP.cache_file(f"icon-{t}", px, env) and PP.species_icon(t, env, root="-"):
            continue
        src = guide_photos.cache_dir(env) / f"{t}.{got[0]['image_type']}"
        jobs.append((src, PP.cache_dir(env) / f"icon-{t}_{px}.jpg", px, "short"))
    run(jobs)
    return none


def apply_review(rows, path):
    """review.csv(spot_id, …, decision)の approve / reject を status に写す。空欄は変えない。→ (承認, 却下, 分からない行)。"""
    by = {r["spot_id"]: r for r in rows}
    ok = ng = 0
    bad = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for x in csv.DictReader(f):
            d = (x.get("decision") or "").strip().lower()
            if not d:
                continue
            r = by.get((x.get("spot_id") or "").strip())
            if r is None or not r["photo"] or d not in ("approve", "reject") or (x.get("file") and x["file"] != r["photo"]["file"]):
                bad.append(f"{x.get('spot_id')}: {d}")        # 見たあとに候補の写真が替わった行も、ここに入る
                continue
            r["status"] = "approved" if d == "approve" else "rejected"
            ok, ng = ok + (d == "approve"), ng + (d == "reject")
    return ok, ng, bad


def place_species(rows, env=None):
    """承認した場所で見られる種(名所の台帳の花の種類・樹種・冬鳥の種、ガイドの表の種)→ {taxon_id: 名前}。種の表に無い名前は入れない。"""
    from ikimonobiyori import observations, yamlcache
    from ikimonobiyori.paths import CATALOG_DIR
    ids = {i for r in rows if r["status"] == "approved" for i in [r["spot_id"], *r["also"]]}
    names = []
    for f in sorted(Path(CATALOG_DIR).glob("*.yaml")):
        for e in (yamlcache.load(f) or {}).get("entries") or []:
            if e.get("id") in ids:
                names += list(e.get("species") or []) + list((e.get("tags") or {}).get("flower_kinds") or [])
    for s in (yamlcache.load(observations.SPOTS_PATH) or {}).get("spots") or []:
        if s["id"] in ids:
            names += [t["name"] if isinstance(t, dict) else t for t in list(s.get("trees") or []) + list(s.get("flower_kinds") or [])]
    for e in (yamlcache.load(guide.CATALOG_PATH) or {}).get("entries") or []:
        if e["id"] in ids:
            names += [k["kind"] for k in e.get("kinds") or [] if k.get("shown")] + [e.get("theme") or ""]
    from ikimonobiyori import ask, guide_answer_page as GAP
    alias = {**(GAP.cfg().get("aliases") or {}), **(ask.load_policy()["plan_page"].get("photo_aliases") or {})}
    table = guide_photos.load_table(env) if env else guide_photos.load_table()
    out = {}
    for n in names:
        t = table.get(n) or table.get(alias.get(n, ""))
        if t:
            out[int(t["taxon_id"])] = t["name"] if "name" in t else n
    return out


def publish(rows, *, env=None, root=None, run=shrink, log=print):
    """承認した写真だけをリポジトリの写真のフォルダに写し、クレジットを作り直す。承認でない写真のファイルは消す。上限を超えるときは、何も書かずに止まる。"""
    pol = PP.policy()
    root = Path(root or PP.PHOTOS_DIR)
    exts = set(pol["extensions"].values())
    shrink_places([r for r in rows if r["status"] == "approved"], env, run)
    files, missing = {}, []                                            # 置くファイル {相対パス: (バイト列, クレジット)}
    for r in rows:
        if r["status"] != "approved" or not r["photo"]:
            continue
        got = PP.cache_file(r["spot_id"], pol["photo_width"]["value"], env) or PP.repo_file("places", r["spot_id"], root)
        if got is None:
            missing.append(r["name"])
            continue
        ph = r["photo"]
        files[f"{pol['places_dir']}/{r['spot_id']}{got.suffix}"] = (got.read_bytes(), (r["name"], ph["author"], ph["license"], ph["page"]))
    sp = place_species(rows, env)
    make_icons(sp, env, run)
    index = []
    for t, name in sorted(sp.items()):
        got = PP.species_icon(t, env, root="-") or PP.species_icon(t, env, root)
        if not got:
            continue                                                  # 手元に写真の無い種: アイコンなし
        m, data = got
        ext = pol["extensions"][m["image_type"]]
        index.append({"taxon_id": t, **{k: m.get(k) for k in ("name", "attribution", "license", "photo_page", "source")}})
        files[f"{pol['species_dir']}/{t}.{ext}"] = (data, (m.get("name") or name, m["attribution"], m["license"], m["photo_page"]))
    total = sum(len(b) for b, _c in files.values())
    if total > pol["max_total_bytes"]["value"]:
        raise ToolError(f"写真の合計が上限を超えます({total} バイト。上限 {pol['max_total_bytes']['value']})。何も書いていません")
    removed = []
    for d in (pol["places_dir"], pol["species_dir"]):
        for p in sorted((root / d).glob("*")) if (root / d).is_dir() else []:
            rel = f"{d}/{p.name}"
            if p.suffix[1:] in exts and rel not in files:
                p.unlink()
                removed.append(rel)
    for rel, (data, _c) in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.is_file() or p.read_bytes() != data:
            p.write_bytes(data)
    if index or (root / pol["species_dir"]).is_dir():
        (root / pol["species_dir"]).mkdir(parents=True, exist_ok=True)
        (root / pol["species_dir"] / "index.yaml").write_text(
            "# 種のアイコンの情報(tools/place_photos.py publish が書く)\n" + yaml.safe_dump({"species": index}, allow_unicode=True, sort_keys=False, width=200),
            encoding="utf-8", newline="\n")
    cell = lambda s: " ".join(str(s or "").split()).replace("|", "\\|")      # noqa: E731
    (root / pol["credits_file"]).write_text(
        "# 写真のクレジット\n\n`tools/place_photos.py publish` が作ります(手で直さない)。それぞれの写真は、作者のライセンスに従います。どれも小さく縮めています。\n\n"
        "| ファイル | 写っているもの | 作者 | ライセンス | 元のページ |\n|---|---|---|---|---|\n"
        + "".join(f"| {rel} | {cell(c[0])} | {cell(c[1])} | {cell(c[2])} | {c[3]} |\n" for rel, (_b, c) in sorted(files.items())), encoding="utf-8", newline="\n")
    big = [rel for rel, (b, _c) in files.items() if len(b) > pol["max_file_bytes"]["value"]]
    return {"files": len(files), "bytes": total, "removed": removed, "missing": missing, "over_150kb": big}


def getters(env=None):
    from ikimonobiyori import __version__
    from ikimonobiyori.config import load_config
    from ikimonobiyori.fetch.live import SessionGetter
    live = load_config()["live"]
    t, hs = live["request_timeout"], live["allowed_hosts_by_subject"]
    g = SessionGetter(user_agent=PP.policy()["net"]["user_agent"].format(version=__version__), connect_s=t["connect_s"], read_s=t["read_s"])
    return g, hs["guide_places"] + hs["guide_photos_commons"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    f = sub.add_parser("fetch")
    f.add_argument("--live", action="store_true")
    f.add_argument("--max-requests", type=int)
    f.add_argument("--limit", type=int, help="この実行で探す場所の数")
    f.add_argument("--first", action="append", default=[], help="先に探す場所の名前")
    f.add_argument("--refresh", action="append", default=[], help="取り直す場所の spot_id")
    i = sub.add_parser("icons")
    i.add_argument("--name", action="append", required=True)
    p = sub.add_parser("publish")
    p.add_argument("--apply-review")
    p.add_argument("--live", action="store_true")
    p.add_argument("--max-requests", type=int)
    a = ap.parse_args(argv)
    rows = PP.rows()
    if a.cmd == "list":
        ps = PP.places()
        have = {r["spot_id"] for r in rows}
        print(f"場所 {len(ps)} か所(座標あり {sum(1 for x in ps if x['point'])}・野鳥 {sum(1 for x in ps if x['bird'])})。情報あり {len(have)}、まだ {sum(1 for x in ps if x['spot_id'] not in have)}")
        return 0
    if a.cmd == "icons":
        table = guide_photos.load_table()
        none = make_icons([table[n]["taxon_id"] for n in a.name if n in table])
        print(f"アイコンの無い種: {none or 'なし'}。表に無い名前: {[n for n in a.name if n not in table] or 'なし'}")
        return 0
    budget = None
    if getattr(a, "live", False):
        why = livegate.refusal()
        if why or not a.max_requests:
            print(why or "--live は --max-requests (1 以上)が要ります", file=sys.stderr)
            return 2
        g, hosts = getters()
        net = PP.policy()["net"]
        budget = netbudget.Budget("place_photos", hosts, min(a.max_requests, net["max_requests_per_run"]["value"]), net["min_interval_s"]["value"])
    if a.cmd == "fetch":
        if budget is None:
            print("fetch は --live が要ります", file=sys.stderr)
            return 2
        have = {r["spot_id"] for r in rows} - set(a.refresh)
        todo = [x for x in PP.places() if (x["spot_id"] in a.refresh if a.refresh else x["spot_id"] not in have)]
        todo.sort(key=lambda x: a.first.index(x["name"]) if x["name"] in a.first else len(a.first))
        if a.refresh:
            for s in a.refresh:
                for q in PP.cache_dir().glob(f"{s}_*"):
                    q.unlink()
        rep = fetch(todo[:a.limit], rows, budget(g), budget(g.get_bytes), save=save_rows, left=budget.left)
        g.close()
        print(json.dumps({**rep, "net": budget.summary()}, ensure_ascii=False, indent=1))
        return 1 if rep["stopped"] else 0
    if a.apply_review:
        ok, ng, bad = apply_review(rows, a.apply_review)
        save_rows(rows)
        print(f"承認 {ok}・却下 {ng}" + (f"・読めなかった行 {len(bad)}: {bad[:10]}" if bad else ""))
    if budget is not None:                                            # 承認した写真のうち、手元に無いものだけ
        from ikimonobiyori.fetch.inat_photos import check_image
        from ikimonobiyori.fetch.place_photos import Client
        pol, rep = PP.policy(), {"images": 0, "skipped": {}}
        images([r for r in rows if r["status"] == "approved" and not PP.repo_file("places", r["spot_id"])],
               Client(budget(g), budget(g.get_bytes), pol["net"]), pol, guide.load_policy()["photos"], check_image, rep, None, budget.left)
        g.close()
    try:
        res = publish(rows)
    except ToolError as ex:
        print(str(ex), file=sys.stderr)
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
