"""生き物の質問に答える手順(段階37。単体で完結する。通信は計測フックの下の iNaturalist の取り直しだけ)。

biyori-hub の concierge_skill/ask.py(段階H8〜H10)が行っていた生き物の手順を、イキモノビヨリの中に移した
(指示書 docs/stage37-H11-instructions.md 2-1)。単体で聞いても、ハブ経由で聞いても、同じコマンド・同じ記録の置き場所を使う。

  python -X utf8 -m ikimonobiyori.ask prepare [--out-dir DIR] [--subject S ...] [--region 語] [--when 明日|今日|今週末|YYYY-MM-DD[,..]] [--origin 横浜] [--now ISO]
  python -X utf8 -m ikimonobiyori.ask inat-refresh --out-dir DIR [--now ISO]     (計測フックの下だけ。呼ぶのは biyori-hub など計測フックを持つ側)
  python -X utf8 -m ikimonobiyori.ask record --out-dir DIR --batch reads.json
  python -X utf8 -m ikimonobiyori.ask facts --out-dir DIR [--fetch-log fetch_log.json]   (対象・地域・日は prepare の値を使う)
  python -X utf8 -m ikimonobiyori.ask plan --out-dir DIR [--subject S] [--explain 名所] [--override 名所 --reason 理由 [--replace 計画の名所]]   (段階56。facts のあと、答えを書く前に)
  python -X utf8 -m ikimonobiyori.ask verify --out-dir DIR --text answer.txt [--gazetteer names.json ...]

作業フォルダ(--out-dir。省くと IKIMONOBIYORI_DATA_DIR の下の ask/<日時>。相対パスは IKIMONOBIYORI_DATA_DIR からの相対。段階70)に plan.json・records.json・facts.json・check.json・
final.txt と、呼び出しの記録 calls.json を書く。記録そのもの(observations/)も IKIMONOBIYORI_DATA_DIR の下(CLAUDE.md 規則 8)。
値・語は data/ask/policy.yaml。"""
import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path


from . import yamlcache
from . import answer_plan as AP
from . import ask_verify as V
from . import livegate, netbudget
from . import offers as OF
from . import origins
from . import observations as O
from . import sources as S
from .paths import DATA_FILES_DIR, PKG, data_dir, data_path, work_path

POLICY_PATH = DATA_FILES_DIR / "ask" / "policy.yaml"


def load_policy(path=None):
    return yamlcache.load(Path(path or POLICY_PATH))


def _clock():
    return O.clock_now()


def parse_dates(when, now):
    """「明日」「今日」「今週末」「YYYY-MM-DD」(複数はカンマ)→ [date]。"""
    today = now.date()
    w = (when or "weekend").strip()
    if w in ("tomorrow", "明日"):
        return [today + timedelta(days=1)]
    if w in ("today", "今日"):
        return [today]
    if w in ("weekend", "今週末"):
        return S.next_weekend(now)
    return [date.fromisoformat(x) for x in w.split(",")]


def _md(d):
    return f"{d.month}/{d.day}"


# ---- この回の記録の結果と「読み直しました」の行(段階H9。ハブから移した) ----

def this_round(records, log, plan_doc=None):
    """この回(同じ作業フォルダ)の記録の結果 → 新しい記録の数・新しい記録が増えたページ・読みに行ったが増えなかったページ。
    records: records.json(record の結果の履歴。by_url = ページごとの written・duplicates)。log: fetch_log(読めなかったページの URL にだけ使う)。
    段階37: 重複(同じ名所・同じ状態・同じ状態の日付)は written に入らないので、ここの数は本当に増えた件数。"""
    pages = {}
    for r in records or []:
        for u in r.get("by_url") or []:
            x = pages.setdefault(u["url"], {"url": u["url"], "publisher": u.get("publisher"), "written": 0, "duplicates": 0})
            x["written"] += u.get("written") or 0
            x["duplicates"] += u.get("duplicates") or 0
    new = [x for x in pages.values() if x["written"] > 0]
    nothing = [x for x in pages.values() if x["written"] == 0]
    tried = {x["url"] for x in pages.values()}
    new_pubs = [(x.get("publisher") or "") for x in new]
    for r in (log or {}).get("read") or []:              # 読んだと書いてあるが、記録に1件も出していないページ(新しい情報は取れなかった)
        p = r.get("publisher") or ""
        if p and any(q.startswith(p) or p.startswith(q) for q in new_pubs if q):
            continue                                      # 新しい記録が増えた発行元の一覧ページ(記録はその先のページで数えた)
        if r.get("url") and r["url"] not in tried:
            nothing.append({"url": r["url"], "publisher": r.get("publisher"), "written": 0, "duplicates": 0, "not_recorded": True})
            tried.add(r["url"])
    failed = [f for f in (log or {}).get("failed") or [] if f.get("url")]
    return {"record_calls": len(records or []), "new_records": sum(x["written"] for x in new), "pages_with_new": new,
            "pages_without_new": nothing, "failed": failed,
            "needs_fetch": bool((plan_doc or {}).get("needs_fetch")) if plan_doc is not None else None,
            "attempted": bool(records) or bool(nothing) or bool(failed)}


def _pubs(pages):
    out = []
    for x in pages:
        p = x.get("publisher") or x["url"]
        if p not in out:
            out.append(p)
    return out


def fetch_line(rnd, now, policy=None):
    """答えの最後の 1〜3 行(取りに行った結果)。この回の record で実際に新しい記録が増えたページの数・発行元だけから作る。"""
    L = (policy or load_policy())["fetch_lines"]
    md = _md(now)
    lines = []
    new = rnd.get("pages_with_new") or []
    if new:
        lines.append(L["new"].format(md=md, pubs="・".join(_pubs(new)), pages=len(new), n=rnd["new_records"]))
    nothing = rnd.get("pages_without_new") or []
    if nothing:
        lines.append((L["nothing_after_new"] if new else L["nothing"]).format(md=md, pubs="・".join(_pubs(nothing))))
    if not new and not nothing and not rnd.get("failed"):
        lines.append(L["fresh"] if rnd.get("needs_fetch") is False else L["none"])
    if rnd.get("failed"):
        lines.append(L["failed"] + " ".join(f["url"] for f in rnd["failed"]))
    return lines


def open_urls_line(rnd, policy=None):
    """段階51: 答えに書いてよい取得の結果は、読めなかったページを利用者が自分で開く 1 行だけ（なければ None）。
    「読み直し、新しい記録が N件増えました」「新しい情報は取れませんでした」のような作業の報告は答えに出さない（lines.fetch は作業の記録として残す）。"""
    L = (policy or load_policy())["fetch_lines"]
    failed = rnd.get("failed") or []
    return (L["failed"] + " ".join(f["url"] for f in failed)) if failed else None


# ---- 名所の名前の一覧(答えの検査器の地名の辞書) ----

def place_names():
    """名所カタログと観察の名所の一覧の名前・市区町村・地域。"""
    names = set()
    files = list((DATA_FILES_DIR / "catalog").glob("*.yaml")) + [O.SPOTS_PATH]
    for f in files:
        if not f.exists() or f.name == "policy.yaml":
            continue
        doc = yamlcache.load(f) or {}
        for e in (doc.get("entries") or []) + (doc.get("spots") or []):
            if not isinstance(e, dict) or e.get("example"):
                continue
            t = e.get("tags") or {}
            for v in (e.get("name"), e.get("city"), e.get("area"), t.get("city"), t.get("area")):
                if isinstance(v, str) and v:
                    names.add(v)
    return sorted(names)


def load_gazetteer_file(path):
    """--gazetteer のファイル(JSON の文字列の配列、または {"names": [...]})→ 名前の一覧。"""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    names = d.get("names") if isinstance(d, dict) else d
    return [x for x in names or [] if isinstance(x, str)]


# ---- 手順 ----

def mark_stale_display(subj, policy):
    """段階52: 古い表示が残ることのある発行元(箱根町観光協会)は、取得日と状態の日付が min_gap_days 以上離れたら、現況の断定に使わない印
    (current.reference_only)を付ける。日付つきの参考として出す。"""
    cfg = ((policy.get("answer_check") or {}).get("stage51") or {}).get("stale_display")
    if not cfg:
        return
    pubs, gap = cfg["publishers"]["value"], cfg["min_gap_days"]["value"]
    for s in subj.values():
        for c in s.get("candidates") or []:
            cur = c.get("current") or {}
            if not cur.get("state_date") or not cur.get("read_at"):
                continue
            if not any(p in (cur.get("publisher") or "") for p in pubs):
                continue
            days = (date.fromisoformat(cur["read_at"][:10]) - date.fromisoformat(cur["state_date"])).days
            if days >= gap:
                cur["reference_only"] = True
                cur["gap_days"] = days


def fetched_path(env=None):
    return data_path("ask/fetched_urls.json", env)


def fetched_today(now, env=None):
    """今日すでに読んだページの URL(同じ日に繰り返し取得しない。段階57 第5部)。"""
    try:
        return set(json.loads(fetched_path(env).read_text(encoding="utf-8")).get(now.date().isoformat()) or [])
    except (OSError, ValueError):
        return set()


def mark_fetched(urls, now, env=None):
    p = fetched_path(env)
    p.parent.mkdir(parents=True, exist_ok=True)
    day = now.date().isoformat()
    p.write_text(json.dumps({day: sorted(fetched_today(now, env) | {u for u in urls if u})}, ensure_ascii=False, indent=0), encoding="utf-8")


def drop_fetched(doc, seen):
    """prepare の出力から、今日読んだページを除く。読むページがすべて今日読んだものの名所は、対象から外す(記録を使い回す)。"""
    if not seen:
        return doc
    for pl in doc["subjects"].values():
        pl["summary_pages"] = [p for p in pl.get("summary_pages") or [] if p.get("url") not in seen]
        kept = []
        for it in pl.get("items") or []:
            pages = it.get("pages") or []
            rest = [p for p in pages if p.get("url") not in seen]
            if pages and not rest:
                continue
            kept.append({**it, "pages": rest})
        pl["items"] = kept
        pl["needs_fetch"] = bool(pl["items"]) or bool(pl["summary_pages"])
    doc["summary_pages"] = [p for pl in doc["subjects"].values() for p in pl.get("summary_pages") or []]
    doc["needs_fetch"] = any(pl.get("needs_fetch") for pl in doc["subjects"].values())
    doc["already_read_today"] = sorted(seen)
    return doc


def record_first_check(workdir, result, now, env=None):
    """段階58 第9部: 答えを作るたびに、初回の検査の不合格数を記録する(同じ作業フォルダの 2 回目以降は記録しない)。"""
    marker = Path(workdir) / "first_check.done"
    if marker.exists():
        return
    marker.write_text("1", encoding="utf-8")
    p = data_path(AP.load_policy()["first_check_file"], env)
    p.parent.mkdir(parents=True, exist_ok=True)
    codes = sorted({e["code"] for s in result["sentences"] for e in s["errors"]} | {e["code"] for e in result["answer_errors"]})
    with p.open("a", encoding="utf-8") as fp:
        fp.write(json.dumps({"at": now.isoformat(), "errors": len(V.report_lines(result)), "codes": codes}, ensure_ascii=False) + "\n")


def minimal_answer(text, facts_doc, plan_doc, result, gazetteer=()):
    """段階58 第9部 e: 不合格の答えを、通らない文を除いて出さない。骨組みから作った最小の答え(検査に通る形)。
    段階63a 第1部: 骨組みも通らなければ、最低限の答え(確認できた範囲・確認できなかったこと・確認の方法)。(段階63 までの 1 行の断りの文は出さない)。
    計画のない古い経路(facts だけの検査)は、これまでどおり通らない文を除く。"""
    if not plan_doc:
        return V.strip(text, result)
    from . import answer_run as AR
    from . import skeleton as SK
    try:
        alt = SK.compose(facts_doc, plan_doc)
        if V.check(alt, facts_doc, gazetteer=gazetteer, plan=plan_doc)["ok"]:
            return alt
    except (KeyError, ValueError, TypeError):
        pass
    return AR.minimal_answer(facts_doc, plan_doc)


def _plan_cfg():
    return AP.load_policy()["last_plan"]


def last_plan_path(env=None):
    return data_path(_plan_cfg()["file"], env)


def _facts_subset(facts_doc, plan_doc):
    """計画に載る名所の事実だけ(直前の答えの写し。使った事実と出典)。"""
    names = {r["name"] for r in plan_doc.get("ranking") or [] if r.get("where") in ("pick", "section")} | {p["name"] for p in plan_doc.get("picks") or []}
    out = {k: v for k, v in facts_doc.items() if k != "subjects"}
    out["subjects"] = {s: {**v, "candidates": [c for c in v.get("candidates") or [] if c["name"] in names], "avoid": [], "nearby_out_of_region": [], "alternatives": []}
                       for s, v in facts_doc["subjects"].items()}
    out.pop("periods", None)
    return out


def save_last_plan(workdir, facts_doc, plan_doc, now, env=None):
    """直前の答えの計画を、データ置き場に保存する(有効期間は data/ask/plan.yaml の last_plan。リポジトリの外)。"""
    from . import compare
    compare.remember(plan_doc, now, env)                               # 段階58 第5部: 比較表の履歴
    p = last_plan_path(env)
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = {"schema": "ikimonobiyori-last-plan/1", "saved_at": now.isoformat(), "workdir": str(workdir), "subject": plan_doc.get("subject"),
           "dates": plan_doc.get("dates"), "origin": plan_doc.get("origin"), "plan": plan_doc, "facts": _facts_subset(facts_doc, plan_doc), "answer": None}
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


def update_last_plan_answer(workdir, text, env=None):
    p = last_plan_path(env)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if doc.get("workdir") == str(workdir):
        doc["answer"] = text
        p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


def load_last_plan(now, env=None):
    """有効期間内の直前の計画。ない・古い・読めないときは None(別の内容を作らない)。"""
    try:
        doc = json.loads(last_plan_path(env).read_text(encoding="utf-8"))
        saved = datetime.fromisoformat(doc["saved_at"])
    except (OSError, ValueError, KeyError):
        return None
    if now < saved or now - saved > timedelta(hours=_plan_cfg()["valid_hours"]):
        return None
    return doc


def restore_workdir(doc):
    """直前の計画の作業フォルダ。消えていれば写しから作り直す。→ フォルダのパス。"""
    wd = Path(doc["workdir"])
    wd.mkdir(parents=True, exist_ok=True)
    for name, key in (("facts.json", "facts"), ("answer_plan.json", "plan")):
        if not (wd / name).exists():
            (wd / name).write_text(json.dumps(doc[key], ensure_ascii=False, indent=1), encoding="utf-8")
    if doc.get("answer") and not (wd / "final.txt").exists():
        (wd / "final.txt").write_text(doc["answer"], encoding="utf-8")
    return wd


def attach_vc_to_bird_candidates(doc, vc_rows):
    """段階67 第2部(承認欄 D): 野鳥の候補で、公園の観察記録(現況・最近の記録)がないとき、同じ場所の承認済みの施設の発信(14日以内)を候補に付ける。
    使った発信には used_in を付け、施設の欄で二重に出さない。"""
    from . import visitor_centers as VC
    subs = [doc.get("subjects") or {}] + [p.get("subjects") or {} for p in doc.get("periods") or []]
    for sub in subs:
        for c in (sub.get("birds") or {}).get("candidates") or []:
            if c.get("current") or any(b.get("kind") == "recent" for b in c.get("park_birds") or []):
                continue
            rep = VC.candidate_report(c.get("name"), vc_rows)
            if rep:
                c["vc_report"] = rep
                for r in vc_rows:
                    if r["center"] == rep["center"]:
                        r.setdefault("used_in", [])
                        if c["name"] not in r["used_in"]:
                            r["used_in"].append(c["name"])


def _omitted_doc(nophoto):
    """2026-12-12 続き(指示書 page-layout-followup §5): ページに出さない作業の記録 {over_limit, no_photo}。"""
    from . import answer_page as APG
    return APG.omitted([], nophoto)


def _remember_omitted(page, path, om, now, env=None):
    from . import answer_page as APG
    APG.remember_omitted(page, path, om, now, env)


class PageUnsupported(Exception):
    """写真つきページに対応していない対象(段階57 第1部)。別のページを作らず、終了コード 2 で止める。"""


class Flow:
    """1 回の質問の手順。作業フォルダの calls.json に、手順ごとの呼び出しを順に追記する(別のコマンドで呼ばれても同じ質問の記録に足す)。"""

    def __init__(self, workdir, now=None, env=None, policy=None, clock=None, obs_kw=None):
        self.workdir = Path(workdir)
        self.obs_kw = obs_kw or {}                         # テスト用: observations の名所の一覧(spots_doc・catalogs)を差し替える
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.env = env
        self.policy = policy or load_policy()
        self.clock = clock or _clock
        self.now = now or self.clock()
        self.calls = self._load("calls.json", [])
        self.notes = []

    def _load(self, name, default):
        try:
            return json.loads((self.workdir / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default

    def _save(self, name, doc):
        (self.workdir / name).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")

    def call(self, step, **kw):
        self.calls.append({"step": step, "module": f"ikimonobiyori.ask", "code": str(PKG), "data_dir": str(data_dir(self.env)),
                           "at": self.clock().isoformat(timespec="seconds"), **kw})

    def save_calls(self):
        self._save("calls.json", self.calls)

    # 1. 取りに行く対象(+ 野鳥の集計の取り直しの対象)
    def prepare(self, subjects, region, dates, origin=None):
        origin = origin or self.policy["default_origin"]
        plans = {s: O.plan(s, region=region, dates=dates, now=self.now, origin=origin, env=self.env, **self.obs_kw) for s in subjects}
        self.call("prepare", subjects=list(subjects), region=region, dates=[d.isoformat() for d in dates], origin=origin,
                  needs_fetch={s: p.get("needs_fetch") for s, p in plans.items()})
        doc = {"schema": "ikimono-ask-plan/1", "subjects": plans, "needs_fetch": any(p.get("needs_fetch") for p in plans.values()),
               "now": self.now.isoformat(), "out_dir": str(self.workdir),
               "summary_pages": [p for pl in plans.values() for p in pl.get("summary_pages") or []],
               "limits": next(iter(plans.values()))["limits"] if plans else None}
        from . import page_cache as PC                                  # 段階63b 第2部: 有効期間の中で読んだページは読み直さない(ページの日付では決めない)
        drop_fetched(doc, fetched_today(self.now, self.env) | PC.fresh_urls(self.now, self.env))      # 段階57 第5部: 同じ日の同じページを読み直さない
        if "birds" in plans:
            doc["inat_refresh"] = self.inat_plan(plans["birds"].get("inat_refresh") or {})
        self._save("params.json", {"subjects": list(subjects), "region": region, "dates": [d.isoformat() for d in dates], "origin": origin,
                                   "now": self.now.isoformat()})
        self._save("plan.json", doc)
        return doc

    def inat_plan(self, ir):
        """野鳥の iNaturalist の集計の取り直しの対象(段階H10 の上限: 1 回の質問につき inat_refresh.max_requests)。
        新しければ calls に skipped: fresh を残す。古ければ、取り直す区域と上限を返す(取り直すのは inat-refresh。計測フックの下だけ)。"""
        if not ir.get("needed") or not ir.get("areas"):
            reason = "fresh" if ir else "no_plan"
            self.call("inat_refresh", skipped=reason, fresh=[x.get("area") for x in ir.get("fresh") or []])
            return {"ran": False, "reason": reason}
        limit = int(ir.get("max_requests") or 0)
        n = min(limit, sum(int(x.get("requests") or 0) for x in ir["areas"]))
        if n < 1:
            self.call("inat_refresh", skipped="no_budget")
            return {"ran": False, "reason": "no_budget"}
        return {"ran": False, "reason": "not_yet", "needed": True, "max_requests": n, "date": ir.get("date"),
                "areas": [x["area"] for x in ir["areas"]], "deferred": ir.get("deferred") or []}

    # 1b. 野鳥の集計の取り直し(計測フック・宣言済みホストの下だけ。CLAUDE.md 規則 6)
    def inat_refresh(self, http_get=None, sleep=None, clock=None):
        plan_doc = self._load("plan.json", {})
        ir = plan_doc.get("inat_refresh") or {}
        if not ir.get("needed"):
            return ir or {"ran": False, "reason": "no_plan"}
        if http_get is None:
            if livegate.under_test():
                self.call("inat_refresh", skipped="under_test")
                return self._inat_done(plan_doc, {"ran": False, "reason": "under_test"})
            why = netbudget.refusal()                # 段階38: 単体でも自前の上限で取りに行く。計測フックの下では BIYORI_ALLOW_LIVE=1 が要る(従来どおり)
            if why:
                self.call("inat_refresh", skipped="not_allowed")
                return self._inat_done(plan_doc, {"ran": False, "reason": "not_allowed"})
        n = ir["max_requests"]
        d = date.fromisoformat(ir.get("date") or self._load("params.json", {}).get("dates", [self.now.date().isoformat()])[0])
        budget = self.budget("inat_counts", O.load_policy()["inat_refresh"]["max_requests_per_question"]["value"], sleep=sleep)
        try:
            res = O.inat_refresh(ir["areas"], d, self.now, max_requests=n, env=self.env, http_get=http_get, sleep=sleep, clock=clock, budget=budget)
            rc = 5 if res.get("errors") else 0
        except Exception as e:                       # 失敗しても止めない(古い集計を日付つきで使う)
            res, rc = {"requests": None, "fetched": [], "deferred": [], "errors": [{"error": str(e)[:200]}]}, 5
        self.call("inat_refresh", max_requests=n, areas=ir["areas"], rc=rc, net=budget.summary())
        out = {"ran": True, "reason": "ran", "rc": rc, "max_requests": n, "requests": res.get("requests"), "fetched": res.get("fetched") or [],
               "deferred": (res.get("deferred") or []) + (ir.get("deferred") or []), "errors": res.get("errors") or [], "net": budget.summary()}
        self._save("inat_refresh.json", out)
        if rc != 0:
            self.notes.append("野鳥の集計の取り直しは失敗。古い集計を日付つきで使います")
        return self._inat_done(plan_doc, out)

    def budget(self, kind, max_requests, hosts=None, interval=None, sleep=None):
        """段階38: 単体の小さな上限(netbudget)。許可ホストは config.yaml の宣言済みホスト、間隔は同じホストへ 1 秒以上(方針)。"""
        from .config import load_config
        cfg = load_config()
        hosts = hosts or cfg["live"]["allowed_hosts_by_subject"]["birds"]
        gap = max(O.load_policy()["fetch_limits"]["same_host_interval_s"], interval or 0)
        kw = {"sleep": sleep} if sleep else {}
        return netbudget.Budget(kind, hosts, max_requests, gap, env=self.env, **kw)

    def _inat_done(self, plan_doc, out):
        plan_doc["inat_refresh"] = {**(plan_doc.get("inat_refresh") or {}), **out}
        self._save("plan.json", plan_doc)
        return out

    # 2. 記録
    def record(self, batch_path):
        """読んだ事実を記録し、結果(ページごとの新しい記録・重複の数 by_url)を records.json に追記する。
        答えの「読み直しました」は、この結果だけから作る。"""
        try:
            batch = json.loads(Path(batch_path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise ValueError(f"読んだ事実の JSON を読めない: {e}") from e
        batch = batch if isinstance(batch, list) else [batch]
        out = O.record(batch, env=self.env, now=self.clock())
        warn = O.count_only_warning(batch)                               # 2026-12-16(本人の決定 4 番): 数だけの状態は警告だけ(止めない)
        if warn:
            print(warn, file=sys.stderr)
            out["warnings"] = [warn]
        from . import pending_sources as PS                             # 本人の返事 6(2026-11-28): 公式の区分のページは一覧に自動で残す・ほかは案内の 1 行
        ps = PS.after_record(out.get("records"), env=self.env, now=self.clock())
        for h in ps["hints"]:
            print(h, file=sys.stderr)
        if ps["added"]:
            out["pending_sources_added"] = ps["added"]
        out.pop("records", None)
        hist = self._load("records.json", [])
        hist.append({"at": self.clock().isoformat(timespec="seconds"), "batch": str(batch_path), "submitted": len(batch),
                     "written": out.get("written"), "duplicates": out.get("duplicates"), "rejected": len(out.get("rejected") or []),
                     "by_url": out.get("by_url")})
        self._save("records.json", hist)
        mark_fetched([u.get("url") for u in out.get("by_url") or []], self.clock(), self.env)
        from . import page_cache as PC                                  # 段階63b 第2部: 取得のキャッシュ(本文は保存しない。取り出した事実のハッシュだけ)
        PC.note(PC.entries_for_batch(batch, [u for u in out.get("by_url") or [] if u.get("url")]), self.clock(), self.env)   # 利用者の記録(URL なし)はキャッシュに入れない
        self.call("record", submitted=len(batch), written=out.get("written"), duplicates=out.get("duplicates"),
                  rejected=len(out.get("rejected") or []))
        return out

    # 3. 材料
    def facts(self, subjects, region, dates, origin=None, fetch_log=None, plan_doc=None, periods=None, wide=False):
        origin = origin or self.policy["default_origin"]
        plan_doc = plan_doc if plan_doc is not None else self._load("plan.json", None)
        wkw = {"wide": True} if wide else {}                     # 段階74: 「遠くても」の質問
        subj = {s: O.facts(s, region=region, dates=dates, now=self.now, origin=origin, env=self.env, **self.obs_kw, **wkw) for s in subjects}
        mark_stale_display(subj, self.policy)
        rnd = this_round(self._load("records.json", []), fetch_log or {}, plan_doc)
        mark_fetched([r.get("url") for r in (fetch_log or {}).get("read") or []], self.now, self.env)
        from . import page_cache as PC                                  # 段階63b 第2部: 読んだ(読めなかった)ページの時刻。読めなかったページも有効期間の中で繰り返し取りに行かない
        recorded = {u["url"] for r in self._load("records.json", []) for u in r.get("by_url") or []}
        PC.note([{"url": r.get("url"), "ok": True} for r in (fetch_log or {}).get("read") or [] if r.get("url") not in recorded]
                + [{"url": r.get("url"), "ok": False, "reason": str(r.get("reason") or "")[:80]} for r in (fetch_log or {}).get("failed") or []],
                self.clock(), self.env)
        inat = (plan_doc or {}).get("inat_refresh")
        if inat and inat.get("reason") == "not_yet":   # 取り直しの対象があったが、計測フックの下で取り直していない(単体で聞いたとき)
            self.call("inat_refresh", skipped="no_measure_hook", areas=inat.get("areas"))
            inat = {**inat, "reason": "no_measure_hook"}
        labels = O.load_policy()["subject_labels"]
        doc = {"schema": "ikimono-ask-facts/1", "now": self.now.isoformat(), "region": region, "origin": origin,
               "dates": [d.isoformat() for d in dates], "subjects": subj, "fetch": fetch_log or {},
               "summary_pages": [p for pl in ((plan_doc or {}).get("subjects") or {}).values() for p in pl.get("summary_pages") or []],
               "this_round": rnd,
               "lines": {"fetch": fetch_line(rnd, self.now, self.policy),
                         "origin_line": origins.line_for(origin, wide=wide),         # 段階57 第8部: 使った出発地の 1 文(答えに書く)。段階74: 「遠くても」は範囲全体の文
                         "practical_rules": True,                        # 段階52: 実用情報の決まり（出た候補の実用情報を書く／なければ決まった一文）を当てる印
                         "answer_rules": "stage51",                      # 段階51: 答えの検査の新しい決まりを当てる印（作業の報告を答えに出さない など）
                         "open_urls": open_urls_line(rnd, self.policy),   # 答えに出してよい唯一の取得の結果: 読めなかったページ（利用者が自分で開く）
                         "scope": self.policy["scope_line"].format(labels="・".join(labels[s] for s in subjects))},
               "inat_refresh": inat, "notes": self.notes}
        if periods:                                       # 段階57 第9部: 期間ごとの材料(同じ記録から。通信しない)
            doc["periods"] = []
            for ds in periods:
                psub = {s: O.facts(s, region=region, dates=ds, now=self.now, origin=origin, env=self.env, **self.obs_kw, **wkw) for s in subjects}
                mark_stale_display(psub, self.policy)
                doc["periods"].append({"dates": [d.isoformat() for d in ds], "subjects": psub})
            doc["dates"] = [d.isoformat() for ds in periods for d in ds]
        from . import visitor_centers as VC               # 段階55 第5部: 承認済みのビジターセンター・自然観察施設の事実（なければキーごと出さない）
        vc = VC.fact_rows(self.now.date(), subjects=list(subjects), env=self.env)
        if vc:
            doc["visitor_centers"] = vc
            attach_vc_to_bird_candidates(doc, vc)          # 段階67 第2部(承認欄 D)
        self._save("facts.json", doc)
        self.call("facts", subjects=list(subjects), new_records=rnd["new_records"], attempted=rnd["attempted"])
        return doc

    # 3b. 写真(段階38。公園ごとの鳥の写真のうち、手元にないものを取りに行く。上限の範囲。足りなければ「写真なし」で止めない)
    def photos(self, http_get=None, http_bytes=None, sleep=None):
        from . import guide, guide_photos, park_page
        from .config import load_config
        from .fetch import commons_photos, inat_photos
        from .fetch.live import LiveError
        facts_doc = self._load("facts.json", None)
        if facts_doc is None:
            raise ValueError("facts.json がない(先に facts を実行する)")
        if list(facts_doc.get("subjects") or {}) != ["birds"]:         # 段階57 第2部: 紅葉・花・総合は、計画に載る種の写真を補う
            return self.plan_photos(facts_doc, http_get, http_bytes)
        if http_get is None:
            why = "under_test" if livegate.under_test() else ("not_allowed" if netbudget.refusal() else None)
            if why:
                self.call("photos", skipped=why)
                out = {"ran": False, "reason": why}
                self._save("photos.json", out)
                return out
        ph = guide.load_policy()["photos"]
        cfg = load_config()
        table = guide_photos.load_table(self.env) if self.env else guide_photos.load_table()
        review = guide_photos.load_review(self.env) if self.env else guide_photos.load_review()
        from datetime import date as _date
        none_cache = guide_photos.load_none(self.env) if self.env else guide_photos.load_none()      # 段階39 A-3: 取れなかった種は探し直さない（負のキャッシュ）
        today = self.now.date() if hasattr(self.now, "date") else _date.today()
        rows, need_search, seen = [], [], []
        for c in park_page.parks(facts_doc, self.policy["park_page"]):
            for b in c["park_birds"]:
                if b["name"] in seen:
                    continue
                seen.append(b["name"])
                if b["name"] in none_cache and guide_photos.none_active(none_cache[b["name"]], today):
                    continue
                t = table.get(b["name"])
                tid = b.get("taxon_id") or (t or {}).get("taxon_id")
                sci = b.get("scientific_name") or (t or {}).get("scientific")
                if tid and sci:
                    rows.append({"name": b["name"], "scientific": sci, "taxon_id": int(tid)})
                elif not inat_photos.skipped(b["name"], ph):
                    need_search.append(b["name"])
        rows = [r for r in rows if str(r["taxon_id"]) not in review]
        has = (lambda t: guide_photos.has_cache(t, self.env)) if self.env else guide_photos.has_cache
        save = (lambda it: guide_photos.save_photo(it, self.env)) if self.env else guide_photos.save_photo
        getter = None
        if http_get is None:
            from .fetch.live import SessionGetter
            t = cfg["live"]["request_timeout"]
            getter = SessionGetter(user_agent=cfg["live"]["user_agent"], connect_s=t["connect_s"], read_s=t["read_s"])
            http_get, http_bytes = getter, getter.get_bytes
        hosts = cfg["live"]["allowed_hosts_by_subject"]["guide_photos"]
        b = self.budget("photos", ph["max_requests_per_run"]["value"], hosts=hosts, interval=ph["min_interval_s"]["value"], sleep=sleep)
        hg, hb = b(http_get), b(http_bytes)
        kw = {"sleep": sleep} if sleep else {}
        rep_ = {"searched": [], "saved": [], "not_used": {}, "status": "ok"}
        try:
            if need_search:
                entered, _no, r1 = inat_photos.build_table(need_search, http_get=hg, ph=ph, max_requests=max(b.left(), 1), **kw)
                rows += [{k: e[k] for k in ("name", "scientific", "taxon_id")} for e in entered]
                rep_["searched"] = [e["name"] for e in entered]
                if entered:                                                                # 段階39: 表に入った行は手元の書き出しに残す（次の実行で探し直さない）
                    guide_photos.add_to_table(entered, "野鳥", self.env) if self.env else guide_photos.add_to_table(entered, "野鳥")
                if r1["status"] != "ok":
                    rep_["status"] = r1["status"]
            todo = [r for r in rows if not has(r["taxon_id"])]
            if todo and b.left() >= 2 and rep_["status"] == "ok":
                got, unused, r2 = inat_photos.fetch_photos(todo, http_get=hg, http_bytes=hb, ph=ph, max_requests=b.left(), has_cache=has,
                                                           skip_photos=guide_photos.load_skip_photos(self.env) if self.env else guide_photos.load_skip_photos(), **kw)
                for item in got:
                    save(item)
                rep_["saved"] += [i["row"]["name"] for i in got]
                rep_["not_used"].update(unused)
                rep_["status"] = r2["status"]
            # iNaturalist に使える写真がない種だけ、Commons(承認済みの通信先)から。少ない種数だけ
            cap = self.policy["net"]["page_photos_commons_max_species"]["value"]
            nocache = [r for r in rows if not has(r["taxon_id"]) and r["name"] in rep_["not_used"] and f"commons:{r['taxon_id']}" not in review][:cap]
            if nocache:
                cm = ph["commons"]
                hs = cfg["live"]["allowed_hosts_by_subject"]
                cb = self.budget("photos_commons", cm["max_requests_per_run"]["value"], hosts=hs["guide_photos_commons"] + hs["guide_places"],
                                 interval=cm["min_interval_s"]["value"], sleep=sleep)
                got, _un, _r3 = commons_photos.fetch_commons(nocache, http_get=cb(http_get), http_bytes=cb(http_bytes), ph=ph, max_requests=cb.left(),
                                                             has_cache=has, on_got=save, **kw)
                rep_["saved"] += [i["row"]["name"] for i in got]
                rep_["commons_net"] = cb.summary()
        except LiveError as e:                         # 上限・許可ホストの外: そこで止める(写真なしで出す)
            rep_["status"] = "stopped"
            rep_["error"] = str(e)[:200]
        finally:
            if getter is not None:
                getter.close()
        found = {r["name"]: r["taxon_id"] for r in rows}
        tried_none = [n for n in seen if n not in found and n in need_search and n not in rep_["searched"] and rep_["status"] == "ok"]             + [r["name"] for r in rows if not has(r["taxon_id"]) and r["name"] in rep_["not_used"]]
        if tried_none:                                                                  # 取りに行って使える写真がなかった種だけ記録する（上限・停止で届かなかった種は記録しない）
            nc = dict(none_cache)
            for n in tried_none:
                nc[n] = {"on": today.isoformat(), "reason": rep_["not_used"].get(n, "対応表に入らなかった")}
            guide_photos._save_none(nc, self.env) if self.env else guide_photos._save_none(nc)
        out = {"ran": True, **rep_, "net": b.summary(),
               "species": [{"name": n, "taxon_id": found.get(n), "photo": bool(found.get(n) and has(found[n]))} for n in seen]}
        self._save("photos.json", out)
        self.call("photos", requests=b.used, saved=len(rep_["saved"]), status=rep_["status"])
        return out

    def plan_photos(self, facts_doc, http_get=None, http_bytes=None):
        """計画に載る種のうち、写真のキャッシュにないものを、対象ごとに補う(確認なし。承認B。取れなければ名前だけの行)。"""
        from . import guide_photos, plan_page
        plan_doc = self._load("answer_plan.json", None)
        if plan_doc is None:
            raise ValueError("answer_plan.json がない(先に plan を実行する)")
        out = {"ran": False, "subjects": {}}
        for sj, names in plan_page.species_by_subject(facts_doc, plan_doc, self.policy["plan_page"]).items():
            res = guide_photos.ensure_for_page(names, plan_page.SUBJECT_WORD[sj], http_get=http_get, http_bytes=http_bytes, env=self.env)
            out["subjects"][sj] = {"names": names, "requests": (res or {}).get("requests"), "saved": (res or {}).get("saved"), "status": (res or {}).get("status")}
            out["ran"] = out["ran"] or res is not None
        self._save("photos.json", out)
        self.call("photos", subjects=list(out["subjects"]))
        return out

    def plan_page(self, facts_doc, gazetteer=(), answer_path=None):
        """紅葉・花・総合のページ: 直前の答えの計画から作る。計画がなければ作らない。"""
        from . import guide, guide_page, guide_photos, plan_page
        plan_doc = self._load("answer_plan.json", None)
        if plan_doc is None:
            raise PageUnsupported(OF.load()["messages"]["no_recent_plan"])
        pol = guide.load_policy()
        gp = pol["photos"]
        table = guide_photos.load_table(self.env) if self.env else guide_photos.load_table()

        def photo_for(name):
            row = table.get(name)
            if not row:
                return None
            return guide_photos.load_photo(row["taxon_id"], self.env) if self.env else guide_photos.load_photo(row["taxon_id"])

        def credit(meta):
            return plan_page.author_credit(meta, gp)             # 状態(開花など)は出さない(段階81 の追記)
        pp = self.policy["plan_page"]
        ap = Path(answer_path) if answer_path else next((self.workdir / n for n in ("final.txt", "answer.txt") if (self.workdir / n).is_file()), None)
        answer = ap.read_text(encoding="utf-8") if ap and ap.is_file() else None
        html_text, lines, shown = plan_page.build(facts_doc, plan_doc, policy=pp, photo_for=photo_for, photo_credit=credit, now=self.now, answer=answer)
        gaz = sorted(set(place_names()) | set(gazetteer))
        chk = V.page_check(lines, facts_doc, gazetteer=gaz)
        d0 = (facts_doc.get("dates") or [self.now.date().isoformat()])[0]
        out = (guide_photos.page_dir(self.env) if self.env else guide_photos.page_dir()) / pp["file"].format(date=d0)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html_text, encoding="utf-8", newline="\n")
        line = pp["reply_line"].format(path=str(out.resolve()))
        nophoto = list(dict.fromkeys(n for v in shown.values() for n, x in v if not x))   # 2026-12-12 続き(§5): ページに出さず、標準エラーと作業の記録へ
        doc = {"path": str(out.resolve()), "line": line, "ok": chk["ok"], "errors": V.report_lines(chk),
               "spots": {k: [{"name": n, "photo": x} for n, x in v] for k, v in shown.items()},
               "omitted": _omitted_doc(nophoto), "notes": [pp["text"]["no_photo_names"].format(names=pp["text"]["names_sep"].join(nophoto))] if nophoto else []}
        _remember_omitted("plan_page", out.resolve(), doc["omitted"], self.now, self.env)
        self._save("page.json", doc)
        self.call("page", ok=chk["ok"], spots=len(shown))
        return doc

    # 3c. 写真つきの公園ページ(段階38)
    def page(self, gazetteer=(), answer_path=None):
        from . import guide, guide_photos, park_page
        from . import profiles as P
        facts_doc = self._load("facts.json", None)
        if facts_doc is None:
            raise ValueError("facts.json がない(先に facts を実行する)")
        if not OF.ask_subjects_supported(list(facts_doc.get("subjects") or {})):      # 段階57 第1部: 未対応の対象で、別のページ(野鳥)を黙って作らない
            raise PageUnsupported(OF.unsupported_theme_message())
        if list(facts_doc["subjects"]) != ["birds"]:                  # 段階57 第2部: 紅葉・花・総合は直前の答えの計画から
            return self.plan_page(facts_doc, gazetteer=gazetteer, answer_path=answer_path)
        gp = guide.load_policy()["photos"]
        table = guide_photos.load_table(self.env) if self.env else guide_photos.load_table()
        pinfo = {x["name"]: x.get("taxon_id") for x in (self._load("photos.json", {}) or {}).get("species") or []}

        def photo_for(b):
            tid = b.get("taxon_id") or pinfo.get(b["name"]) or (table.get(b["name"]) or {}).get("taxon_id")
            if not tid:
                return None
            return guide_photos.load_photo(tid, self.env) if self.env else guide_photos.load_photo(tid)
        care = P.load_profiles()["birds"]["care"]["manners"]
        ap = Path(answer_path) if answer_path else next((self.workdir / n for n in ("final.txt", "answer.txt") if (self.workdir / n).is_file()), None)
        answer = ap.read_text(encoding="utf-8") if ap and ap.is_file() else None             # 答えの結論と順位をページの先頭に使う
        html_text, lines, shown = park_page.build(facts_doc, policy=self.policy["park_page"], photo_for=photo_for, author_re=gp["html"]["author_re"],
                                                  commons_source_id=gp["commons"]["source_id"], now=self.now, care=care, answer=answer)
        gaz = sorted(set(place_names()) | set(gazetteer))
        chk = V.page_check(lines, facts_doc, gazetteer=gaz)
        d0 = (facts_doc.get("dates") or [self.now.date().isoformat()])[0]
        out = (guide_photos.page_dir(self.env) if self.env else guide_photos.page_dir()) / self.policy["park_page"]["file"].format(date=d0)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html_text, encoding="utf-8", newline="\n")
        line = self.policy["park_page"]["reply_line"].format(path=str(out.resolve()))
        nophoto = list(dict.fromkeys(n for v in shown.values() for n, x in v if not x))   # 2026-12-12 続き(§5): ページに出さず、標準エラーと作業の記録へ
        t = self.policy["park_page"]["text"]
        doc = {"path": str(out.resolve()), "line": line, "ok": chk["ok"], "errors": V.report_lines(chk),
               "parks": [{"name": k, "birds": [{"name": n, "photo": x} for n, x in v]} for k, v in shown.items()],
               "omitted": _omitted_doc(nophoto), "notes": [t["nophoto_names"].format(names=t["names_sep"].join(nophoto))] if nophoto else []}
        _remember_omitted("park_page", out.resolve(), doc["omitted"], self.now, self.env)
        self._save("page.json", doc)
        self.call("page", ok=chk["ok"], parks=len(shown))
        return doc

    def offers_now(self, facts_doc, plan_doc=None):
        """答えの末尾に付けてよい案内の一覧。写真の候補は、対象ごとの載せられる種名。"""
        from . import park_page, plan_page
        subs = list(facts_doc.get("subjects") or {})
        if subs == ["birds"]:
            has = any(c.get("park_birds") for c in park_page.parks(facts_doc, self.policy["park_page"]))
        else:
            has = bool(plan_doc) and plan_page.has_photo_candidates(facts_doc, plan_doc, self.policy["plan_page"])
        from . import compare
        return OF.available({"subject_supported": OF.ask_subjects_supported(subs), "plan": True, "photo_candidates": has,
                             "compare_history": compare.can_compare(self.now, self.env, pending=1)})

    # 3d. 答えの計画(段階56)。facts.json から、狙い別の節・今回のおすすめ・不採用の理由をコードで決める
    def area_plan(self, names, subject=None):
        """エリアごとの計画(段階58 第1部)。辞書にない名前は lines.area_unknown に 1 文で残す。"""
        from . import areas as AR
        facts_doc = self._load("facts.json", None)
        if facts_doc is None:
            raise ValueError("facts.json がない(先に facts を実行する)")
        subs = list(facts_doc["subjects"])
        sj = subject or subs[0]
        d = AR.describe(names)
        doc = AP.build_periods(facts_doc, area_rows=d["found"]) if facts_doc.get("periods") else AP.build_areas(facts_doc, d["found"], sj)
        doc["area_unknown"] = d["unknown"]
        doc["offers"] = []
        self._save("answer_plan.json", doc)
        if not getattr(self, "quiet", False):
            save_last_plan(self.workdir, facts_doc, doc, self.now, self.env)
        self.call("plan", subject="areas", picks=len(doc["picks"]), sections=len(doc["segments"]), overrides=0)
        return doc

    def plan(self, subject=None, override=None, reason=None, replace=None, refine=None):
        facts_doc = self._load("facts.json", None)
        if facts_doc is None:
            raise ValueError("facts.json がない(先に facts を実行する)")
        subs = list(facts_doc["subjects"])
        if facts_doc.get("periods"):                                  # 段階57 第9部: 期間が 2 つ。期間ごとの計画
            doc = AP.build_periods(facts_doc)
            doc["offers"] = []
            AP.attach_region_parts(doc, facts_doc)                       # 段階62 第2部: 複数の都県の指定は、地域ごとの節(1 つの計画)
            self._save("answer_plan.json", doc)
            if not getattr(self, "quiet", False):          # 段階75: ガイドの資料を作るときは直前の計画・履歴を残さない
                save_last_plan(self.workdir, facts_doc, doc, self.now, self.env)
            self.call("plan", subject="periods", picks=len(doc["picks"]), sections=len(doc["segments"]), overrides=0)
            return doc
        sj = subject or ("all" if len(subs) > 1 else subs[0])         # 対象が複数の質問(総合)は all
        old = self._load("answer_plan.json", None)
        keep = (old or {}).get("overrides") if old and old.get("subject") == sj else []
        refine = refine or (None if override is None else (old or {}).get("refine"))
        doc = AP.build_all(facts_doc, overrides=keep, refine=refine) if sj == "all" else AP.build(facts_doc, sj, overrides=keep, refine=refine)
        if override:
            AP.add_override(doc, override, reason, replace=replace, at=self.now.isoformat())
        AP.attach_region_parts(doc, facts_doc)                           # 段階62 第2部: 複数の都県の指定は、地域ごとの節(1 つの計画)
        doc["offers"] = self.offers_now(facts_doc, doc)               # 段階57 第1部: この答えの末尾に付けてよい案内(条件を満たすものだけ)
        self._save("answer_plan.json", doc)
        if not getattr(self, "quiet", False):
            save_last_plan(self.workdir, facts_doc, doc, self.now, self.env)   # 段階57 第2部: 直前の答えの計画(ページ・追質問が引き継ぐ)
        self.call("plan", subject=sj, picks=len(doc["picks"]), sections=len(doc["sections"]), overrides=len(doc["overrides"]))
        return doc

    # 4. 検査
    def verify(self, text, gazetteer=(), reply=False, place=False):
        facts_doc = self._load("facts.json", None)
        if facts_doc is None:
            raise ValueError("facts.json がない(先に facts を実行する)")
        gaz = sorted(set(place_names()) | set(gazetteer))
        if reply:                                     # 段階38: 利用者への返事の全文(答えの本文 + ページの場所の 1 行)
            r = V.reply_check(text, facts_doc, gazetteer=gaz, page_line=(self._load("page.json", {}) or {}).get("line"),
                              offers=OF.texts((self._load("answer_plan.json", None) or {}).get("offers")))
            self._save("check_reply.json", r)
            final = text if r["ok"] else V.strip(r["checked_text"], r)
            (self.workdir / "final_reply.txt").write_text(final, encoding="utf-8")
            self.call("verify", reply=True, ok=r["ok"], errors=len(V.report_lines(r)))
            return r, final
        plan_doc = self._load("answer_plan.json", None)
        if place:                                   # 段階60 第8部: 場所の質問(ask place の行で作った 1 か所の答え)。計画の照合と候補数の下限は当てない
            r = self._place_check(text, facts_doc, gaz)
            plan_doc = None
        else:
            r = V.check(text, facts_doc, gazetteer=gaz, plan=plan_doc)
        self._save("check.json", r)
        record_first_check(self.workdir, r, self.now, self.env)
        final = text if r["ok"] else minimal_answer(text, facts_doc, plan_doc, r, gaz)
        (self.workdir / "final.txt").write_text(final, encoding="utf-8")
        update_last_plan_answer(self.workdir, final, self.env)
        self.call("verify", ok=r["ok"], errors=len(V.report_lines(r)))
        return r, final


    # 5. 事実の一致検査(段階60 第2部)
    def _place_check(self, text, facts_doc, gaz):
        r = V.check(text, facts_doc, gazetteer=gaz, plan=None)
        skip = set(AP.load_policy()["place_answer"]["verify_skip"])
        r["answer_errors"] = [e for e in r["answer_errors"] if e["code"] not in skip]
        r["ok"] = not r["answer_errors"] and all(not x["errors"] for x in r["sentences"])
        return r

    def polish_check(self, text, skeleton=None, generic=False, question=None, place=False):
        """整えた文章を、骨組みとの事実の一致検査と通常の検査に通す。整えなおしは 1 回まで。通らなければ骨組みのまま出す。
        戻り値 (use, final, fact_result, verify_errors)。use は polished・retry・skeleton。"""
        from . import polish as PL
        if skeleton is None:
            sp = self.workdir / "skeleton.txt"
            if not sp.exists():
                raise ValueError("skeleton.txt がない(先に skeleton を実行する)")
            skeleton = sp.read_text(encoding="utf-8")
        facts_doc = None if generic else self._load("facts.json", None)
        if not generic and facts_doc is None:
            raise ValueError("facts.json がない(先に facts を実行する)")
        fr = PL.check(skeleton, text, polish_names(facts_doc))
        plan_doc = self._load("answer_plan.json", None)
        gaz = sorted(set(place_names()))
        if generic and question:                     # 知識の答え: knowledge-answer と同じ検査(カードの事実・出典・型)。行事の答えは行事用の検査
            from . import intent
            if intent.classify(question) == "event":
                verrs = [e["detail"] for e in intent.check_event(text, (self.now or _clock()).date())]
            else:
                verrs = [e["detail"] for e in intent.check(text, intent.cards_for(question))]
        elif generic:
            vr = V.generic_check(text)
            verrs = [e["detail"] for e in vr["errors"]]
        elif place:
            verrs = V.report_lines(self._place_check(text, facts_doc, gaz))
        else:
            vr = V.check(text, facts_doc, gazetteer=gaz, plan=plan_doc)
            verrs = V.report_lines(vr)
        use, state = PL.decide(self._load("polish.json", None), skeleton, fr["ok"], not verrs)
        self._save("polish.json", state)
        self._save("check_polish.json", {"fact": fr, "verify_errors": verrs, "use": use, "attempts": state["attempts"]})
        final = None
        if use == "polished":
            final = text
        elif use == "skeleton":
            if generic or (self._place_check(skeleton, facts_doc, gaz) if place else V.check(skeleton, facts_doc, gazetteer=gaz, plan=plan_doc))["ok"]:
                final = skeleton
            else:
                final = minimal_answer(skeleton, facts_doc, plan_doc, V.check(skeleton, facts_doc, gazetteer=gaz, plan=plan_doc), gaz)
        if final is not None:
            (self.workdir / "final.txt").write_text(final, encoding="utf-8")
            if not generic:
                update_last_plan_answer(self.workdir, final, self.env)
        self.call("polish-check", use=use, attempts=state["attempts"], fact_errors=len(fr["errors"]), verify_errors=len(verrs))
        return use, final, fr, verrs


def polish_names(facts_doc=None):
    """事実の一致検査で照合する名前: 名所・市区町村・地域、鳥の和名、野草の種名、施設名、その答えの候補・樹種・花の種類。"""
    names = set(place_names()) | set(O.known_bird_names())
    try:
        sp = yamlcache.load((DATA_FILES_DIR / "guide" / "wildflower_species.yaml")) or {}
        names |= {x["name"] for x in sp.get("species") or [] if x.get("name")}
    except OSError:
        pass
    try:
        from . import visitor_centers as VC
        names |= {c["name"] for c in VC.load_centers() if c.get("name")}
    except (OSError, KeyError):
        pass
    for sj in ((facts_doc or {}).get("subjects") or {}).values():
        for c in sj.get("candidates") or []:
            names |= {n for n in [c.get("name"), *(c.get("aliases") or []), *(c.get("tree_species") or []), *(c.get("flower_kinds") or [])] if n}
    return sorted(names)


def run(params, *, workdir, fetcher=None, now=None, env=None, clock=None, obs_kw=None):
    """手順をまとめて流す(テストのため)。fetcher(plan_doc) → (読んだ事実の配列, fetch_log)。
    記録が新しければ fetcher を呼ばない。同じ質問の中で取りに行くのは 1 回だけ。"""
    f = Flow(workdir, now=now, env=env, clock=clock, obs_kw=obs_kw)
    subjects, region, dates, origin = params["subjects"], params.get("region"), params["dates"], params.get("origin")
    p = f.prepare(subjects, region, dates, origin)
    log = {}
    if p["needs_fetch"] and fetcher is not None:
        reads, log = fetcher(p)
        if reads:
            bp = Path(workdir) / "reads.json"
            bp.write_text(json.dumps(reads, ensure_ascii=False), encoding="utf-8")
            f.record(bp)
    doc = f.facts(subjects, region, dates, origin, fetch_log=log, plan_doc=f._load("plan.json", p))
    f.save_calls()
    return f, doc


# ---- CLI ----

def _out(doc):
    sys.stdout.write(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")


def main(argv=None, http_get=None):
    ap = argparse.ArgumentParser(prog="ask", description="生き物の質問に答える手順(prepare → 読む → record → facts → 答えを書く → verify)")
    sub = ap.add_subparsers(dest="step", required=True)
    for name in ("prepare", "facts"):
        p = sub.add_parser(name)
        p.add_argument("--out-dir", required=(name != "prepare"))
        p.add_argument("--subject", action="append", choices=O.load_policy()["subjects"])
        p.add_argument("--region")
        p.add_argument("--when", help="明日 / 今日 / 今週末 / YYYY-MM-DD[,YYYY-MM-DD]")
        p.add_argument("--origin")
        p.add_argument("--now")
        if name == "facts":
            p.add_argument("--periods", help="期間が 2 つの質問(「今週末か来週末」): 2026-11-07,2026-11-08;2026-11-14,2026-11-15")
            p.add_argument("--fetch-log", help="読んだ・読めなかったページ {read:[{url,publisher}], failed:[{url,reason}]}")
    p = sub.add_parser("inat-refresh")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--now")
    p = sub.add_parser("record", help="読んだ事実を記録する。利用者が現地で確認した記録は source_class: user(URL なし・state_date と state(言葉のまま)が要る・part・unseen は任意)")
    p.add_argument("--out-dir", help="作業フォルダ(省くとデータ置き場 IKIMONOBIYORI_DATA_DIR。本人の決定 2026-12-04)")
    p.add_argument("--batch", required=True)
    p = sub.add_parser("photos", help="答えに載る種の写真のうち、手元にないものを取りに行く(段階38・57。上限の範囲)")
    p.add_argument("--out-dir", help="作業フォルダ(省くと直前の計画)")
    p = sub.add_parser("page", help="直前の答えの写真つきページ(野鳥は公園ごと。紅葉・花・総合は計画から。段階38・57)")
    p.add_argument("--out-dir", help="作業フォルダ(省くと直前の計画。24時間より前・なければ作らない)")
    p.add_argument("--open", action="store_true", help="手元のブラウザで開く")
    p.add_argument("--answer", default=None, help="答えの文章のファイル(省略: 作業フォルダの final.txt か answer.txt)。ページの結論・順位に使う")
    p.add_argument("--include-candidate-photos", action="store_true", help="見本だけ: まだ承認していない場所の写真も「[仮] 未承認の写真」と付けて載せる(公開しない)")
    p = sub.add_parser("photo-review", help="段階82 第4部: 写真の点検。list(未点検・点検済みの一覧)/ set --name <和名> --verdict ok|ng [--reason]")
    p.add_argument("action", choices=["list", "set", "none"])   # none: 合う写真がなかった種を写真なしにする(取り直さない)
    p.add_argument("--name", default=None)
    p.add_argument("--verdict", choices=["ok", "ng"], default=None)
    p.add_argument("--reason", default=None)
    p.add_argument("--unchecked", action="store_true", help="list: 未点検の写真だけ")
    p = sub.add_parser("photo-reply", help="段階82 第4部 4.5: 写真を指摘されて直したあとの最後の文(決まった短い文 + リンク)。出力を一字一句そのまま送る")
    p.add_argument("--name", action="append", default=[], help="直した種の和名(複数可)")
    p.add_argument("--url", default=None)
    p = sub.add_parser("page-reply", help="段階81 の続き: ページを頼まれたときの最後の文(決まった案内 + ページのリンク)。出力を一字一句そのまま送る")
    p.add_argument("--url", default=None, help="公開したページのリンク(https://claude.ai/artifact/…)。省くとページのファイルの場所")
    p = sub.add_parser("audit", help="段階85 第3部: 取りこぼしの点検(記録にある名所のうち資料に入らなかったものを理由ごとに数える。通信しない)。標準出力は Markdown の表と一覧")
    p.add_argument("--species", help="点検する種(読点・カンマ区切り。省くと全部)")
    p.add_argument("--kinds", default="species,month,place", help="質問の型(species・month・place)")
    p.add_argument("--json", dest="json_out", help="結果の JSON を書くファイル(データ置き場の下を勧める)")
    p.add_argument("--now")
    sub.add_parser("source-urls", help="段階85 第2部: 「出典を見せて」「URL を教えて」のとき、直前の答えの URL つきの出典。出力を一字一句そのまま送る")
    p = sub.add_parser("plan", help="答えの計画(狙い別の節・今回のおすすめ・不採用の理由)をコードで作る(段階56)")
    p.add_argument("--out-dir", help="作業フォルダ(--refine のときは省くと直前の計画)")
    p.add_argument("--area", action="append", default=[], help="エリア名(複数可)。エリアごとの計画を作る(段階58)")
    p.add_argument("--area-question", help="質問の文からエリアを取り出して計画を作る(段階58)")
    p.add_argument("--refine", help="追質問の語(近場・山歩き・遠出・ライトアップなど)。同日の記録と計画だけで選び直す。通信しない(段階57)")
    p.add_argument("--subject", choices=list(O.load_policy()["subjects"]) + ["all"], help="省くと、対象が1つならそれ、複数なら all(総合)")
    p.add_argument("--explain", help="名所の順位・点数の内訳・不採用の理由を見る")
    p.add_argument("--override", help="計画にない名所を答えに足す(--reason が要る)")
    p.add_argument("--reason")
    p.add_argument("--replace", help="--override で差し替える計画の名所")
    p = sub.add_parser("verify")
    p.add_argument("draft", nargs="?", help="段階75: ガイドが書いた答えの下書きのファイル(--brief と使う)")
    p.add_argument("--brief", help="段階75: 資料の id(ask brief の出力)。下書きを資料と照らし、合格なら最終の文を出す")
    p.add_argument("--out-dir")
    p.add_argument("--text")
    p.add_argument("--generic", action="store_true", help="facts を持たない経路(桜・梅などの guide find の出力・検索だけの答え)の検査。--out-dir は不要(段階39 B-1)")
    p.add_argument("--reply", action="store_true", help="利用者への返事の全文を検査する(答えの本文の外の文も。ページの場所の 1 行は外す)")
    p.add_argument("--gazetteer", action="append", default=[], help="地名の一覧(JSON の文字列の配列)。名所カタログの名前に足す")
    p.add_argument("--clarify", action="store_true", help="--generic のとき: 対象・場所・日付のどれも特定できず、答えの代わりに聞き返す 1 文(段階57 第13部)")
    p.add_argument("--theme", help="--generic のとき: 答えのテーマの語。写真つきページに未対応のテーマなら、案内の文を不合格にする(段階57)")
    p.add_argument("--place", action="store_true", help="場所の質問の答え(ask place の行で作った答え)。計画の照合と候補数の下限を当てない(段階60)")
    p.add_argument("--question", help="--generic のとき: 質問の文。意図が行事(観察会・講座・展示)なら、行事用の検査(台帳との照合。候補数の下限は当てない)")
    p.add_argument("--now", help="--generic --question の行事の検査: 行事の日付と比べる時刻(ISO 8601。省くと今日)")
    p = sub.add_parser("brief", help="段階75: ガイドの資料(候補と順位・確かめた事実・知識カード・足りないもの・決まり)を作る。段階85: 候補の現況のページ(有効期間切れ)を最大 5 ページ・25 秒まで読み直す。標準出力は id とパスの 3 行と、4 行目に「次にすること」(2026-12-03)")
    p.add_argument("question_pos", nargs="?", metavar="question", help="質問の文")
    p.add_argument("--question")
    p.add_argument("--prev", help="続けて聞く質問: 前の質問の資料の id")
    p.add_argument("--now")
    p.add_argument("--origin", help="出発地(質問の文から取り出すときと同じ表の名前: 横浜・東京・data/ask/origins.yaml など。「緯度,経度」も可)。省くと質問の文から(無ければ東京 = 東京駅。2026-12-14 から。以前は横浜)。既定の東京を渡すと省いたのと同じ。表に無い名前は終了コード 2(2026-12-01)")
    p.add_argument("--no-refresh", action="store_true", help="候補の現況のページを読み直さない(この読み直しの通信をしない。ほかの取得の扱いは変えていない)。資料の auto_refresh.refused に、引数で切ったことが入る(2026-12-01)")
    p.add_argument("--out-dir", help=argparse.SUPPRESS)
    p = sub.add_parser("research", help="段階78 第4部: その場で調べる。fetch <URL> --brief <id>(公式ページの本文を読む。1 つの質問で 3 ページ・2 分まで)|record --brief <id> --file <JSON>|list")
    p.add_argument("action", choices=["fetch", "record", "list", "searched", "pending", "seen", "unread"])   # unread: 読めなかった情報源を残す(2026-12-07 夜 第7部 7-2)   # pending・seen: 指示書 open-question-breadth の続き 第1部(見つけた公式ページの一覧に残す・一覧のページを読めた印)
    p.add_argument("url", nargs="?")
    p.add_argument("--place", help="searched: 今年の現況を調べた名所(資料の節「調べる」の名前。指示書 current-status 第 4・6 部)")
    p.add_argument("--none", dest="none_reason", help="searched: 新しい情報が取れなかったときの理由(短く)")
    p.add_argument("--reason", dest="unread_reason", help="unread: 読めなかった理由(短く。答えには出さない)")
    p.add_argument("--publisher", help="fetch: 公式の一覧にないホスト(観光協会の独自ドメインなど)の発行元の名前。本文にその名前があるときだけ読む")
    p.add_argument("--brief")
    p.add_argument("--file")
    p.add_argument("--now")
    p = sub.add_parser("gaps", help="段階78 第5部: 足りなかったことの回数(対象×場所)。--json で JSON")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("polish-check", help="整えた文章と骨組みの事実の一致検査 + 通常の検査(段階60)。整えなおしは 1 回まで。通らなければ骨組みのまま final.txt に書く")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--text", required=True, help="整えた文章")
    p.add_argument("--skeleton", help="骨組みのファイル(省くと作業フォルダの skeleton.txt)")
    p.add_argument("--generic", action="store_true", help="facts を持たない経路(知識の答え・guide find の出力など)")
    p.add_argument("--question", help="--generic のとき: 知識の答えの質問の文(ガイドの目がカードの事実のままかも確かめる)")
    p.add_argument("--place", action="store_true", help="場所の質問の答え(ask verify --place と同じ検査)")
    p = sub.add_parser("refresh", help="答えの前に読むページの一覧(今回のおすすめの候補のうち、現況を最後に読んでから有効期間を過ぎたもの・ないもの。最大 3 ページ。読むのはエージェントの道具。段階57・63b)")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--plan", action="store_true", help="計画の上位候補から(既定)")
    p = sub.add_parser("intent", help="質問の意図の分類(知識・違い・雑談・場所と時期・今の状況・計画)。段階59")
    p.add_argument("--question", required=True)
    p = sub.add_parser("knowledge-answer", help="知識の質問の答えをカードから作り、検査する(段階59)。カードがなければ終了コード 3(先に調べて記録する)")
    p.add_argument("--question", required=True)
    p.add_argument("--month", type=int)
    p.add_argument("--now", help="行事の質問: 行事の日付と比べる時刻(ISO 8601。省くと今日)")
    p = sub.add_parser("knowledge", help="ネイチャーガイドの知識カード(段階59)。add|list|search|show|backup(段階60。commit だけ。push は本人)|audit-subject(段階72。主語のない文の一覧)")
    p.add_argument("action", choices=["add", "list", "search", "show", "backup", "audit-subject", "narrative", "rename", "retire", "add-fact", "tag-themes", "contrasts"])   # contrasts: 段階82 の続き(2 つの種の見分け方の項目を --file の JSON で付ける)。段階78: narrative = カードの文に語りの種類の項目を足す。段階80: rename・retire・add-fact(控えを残す)
    p.add_argument("--new-title", help="rename: 新しい題名")
    p.add_argument("--reason", help="retire: 取り下げの理由(rename・add-fact では控えに残すメモ)")
    p.add_argument("--fact", help="add-fact: 足す事実(出典の本文と照らしてから)")
    p.add_argument("--narrative", help="add-fact: 足す事実の語りの種類(例: 次の季節)")
    p.add_argument("--file", help="add: カードの JSON(1 枚か配列)")
    p.add_argument("--include-retired", action="store_true", help="段階85: search で取り下げたカードも出す(既定は出さない)")
    p.add_argument("--place")
    p.add_argument("--category")
    p.add_argument("--month", type=int)
    p.add_argument("--text")
    p.add_argument("--title")
    p = sub.add_parser("combo", help="複数テーマの組み合わせ(同じ地点・近くだけ。段階58)")
    p.add_argument("--a", required=True, help="対象(autumn_leaves・flowers・birds・wintering_birds)")
    p.add_argument("--b", required=True)
    p = sub.add_parser("skeleton", help="計画から答えの骨組みを作る(冒頭・日付・出発地・今回のおすすめ・節・確かさ・出典。段階58)。事実を足さず変えずに言い回しだけ整える")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--defaulted-date", action="store_true", help="日付の指定がなかった質問(冒頭に 1 文を入れる)")
    p = sub.add_parser("dates", help="質問の文から日付の既定を決める(今週末、計画段階の質問は今週末と来週末。段階58)")
    p.add_argument("--question", required=True)
    p = sub.add_parser("place-alias", help="確かめた場所の別名を手元に足す(段階58。次回から使う)")
    p.add_argument("--add", required=True, help="別名")
    p.add_argument("--official", required=True, help="正式名称")
    p = sub.add_parser("sources", help="利用者向けの情報源の一覧(段階62。種類別の件数と代表的な名称。通信しない)")
    p.add_argument("--review", action="store_true", help="確認中の件数も出す(利用者が承認について聞いたときだけ)")
    p.add_argument("--explain", help="利用者が聞いた語(台帳・承認)の説明を利用者の語で出す")
    p.add_argument("--approval", action="store_true", help="承認の一覧(docs/sources-approval.md)を台帳から作って出す(段階65 第3部。開発用)")
    p = sub.add_parser("compare", help="ここまでの候補の比較表をコードで作る(履歴の計画が 2 件以上のとき。段階58)")
    p = sub.add_parser("import-csv", help="公式の機械可読データの本文を記録にする(段階57。山梨県の紅葉状況 CSV。承認されるまで答えには出ない。本文は保存しない)")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--csv", required=True, help="読んだ CSV の本文のファイル")
    p.add_argument("--csv-url", required=True, help="ページのリンクから辿った CSV の URL")
    p.add_argument("--updated", required=True, help="ページの更新日 YYYY-MM-DD")
    p = sub.add_parser("place", help="場所を指定した質問: 名所の一覧との照合と、場所ごとの事実。一覧にない場所は検索語を返す(段階57。通信しない)")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--question", help="質問の文(場所名を取り出す)")
    p.add_argument("--name", action="append", default=[], help="場所名(複数可)")
    p.add_argument("--subject", default="autumn_leaves")
    p = sub.add_parser("origin", help="質問の文から出発地を決める(追質問だけ前の出発地を引き継ぐ。段階57)")
    p.add_argument("--question", help="質問の文")
    p.add_argument("--follow-up", action="store_true", help="直前の質問の追質問(同じ話題の続き)のとき")
    p.add_argument("--add", help="Wikidata で確かめた出発地を手元に足す(--lat --lon --qid)")
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--qid")
    p.add_argument("--prefecture")
    p = sub.add_parser("answer", help="一発コマンド(段階63a): 質問の文 → 必ず空でない答えの本文(標準出力)と状態(標準エラー)。通信しない")
    p.add_argument("--question", required=True)
    p.add_argument("--polished", help="書き手が整えた文章のファイル(任意。骨組みとの事実の一致と必須の検査に通れば、それを答えにする)")
    p.add_argument("--out-dir", help="作業フォルダ(省くとデータ置き場の ask/<日時>)")
    p.add_argument("--now")
    p.add_argument("--json", action="store_true", help="結果をすべて JSON で出す(デバッグ用)")
    p = sub.add_parser("checks", help="答えの検査の記録(データ置き場の logs/answers.jsonl)の集計(段階63a 第5部)。report: よく落ちる検査・フォールバックの段の割合")
    p.add_argument("action", choices=["report"])
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("warm", help="「今日の準備」: 承認済みの情報源のうち、有効期間を過ぎたものの一覧(優先順)。読むのはエージェントの道具。通信しない(段階63b)")
    p.add_argument("--now")
    p.add_argument("--mark", action="append", default=[], help="記録する事実がなかった・読めなかったページの URL(読んだ時刻だけを残す)")
    p.add_argument("--failed", help="--mark のページが読めなかった理由")
    p = sub.add_parser("vc-record", help="施設の発信(ビジターセンター)の読んだ事実を記録する(段階55 の規則。段階63b: 読んだ時刻を取得のキャッシュに残す)")
    p.add_argument("--batch", required=True)
    p = sub.add_parser("record-unverified", help="一般に知られた名所を「未確認」として記録(段階72 第5部。名前・都県・市町村・テーマ・例年の月だけ。データ置き場)。--verify で確かめ済みの印")
    p.add_argument("--batch", help="記録の JSON(1 件か配列)。項目は name・prefecture(必須)・city・theme・months")
    p.add_argument("--verify", help="確かめて通常の名所として記録した名前(確かめ済みの印を付ける)")
    p.add_argument("--prefecture", help="--verify の都県")
    sub.add_parser("coverage", help="探索範囲の都県ごとのデータの棚卸し(段階72 第4部 1。通信しない・書き込まない。Markdown の表)")
    p = sub.add_parser("final-check", help="最終メッセージの検査(段階69 第1部): 利用者に送るメッセージ全体から、作業メモ・提案・質問の文を消し、送ってよい文だけを出す。出力を一字一句そのまま送る")
    p.add_argument("--text", help="最終メッセージのファイル(省くと標準入力)")
    p.add_argument("--answer", help="ask answer の出力のファイル(省くと直前の ask answer の答え)")
    p.add_argument("--now")
    p = sub.add_parser("unsupported", help="今できないことを頼まれたときの 1 行(と、条件を満たす別の案内)。段階57 第1部")
    p.add_argument("--what", required=True, help="今できないこと(例: 紅葉の写真つきページ)")
    p.add_argument("--out-dir", help="作業フォルダ(あれば、計画の案内を添える)")
    a = ap.parse_args(argv)
    pol = load_policy()
    if a.step == "record" and not a.out_dir:       # 本人の決定 2026-12-04: record の --out-dir を省いたらデータ置き場に書く(エージェントが --out-dir 無しで 1 回失敗していた)
        from .paths import data_dir
        a.out_dir = str(data_dir())
    if getattr(a, "out_dir", None):                # 段階70 第2部: 相対パスはデータ置き場からの相対(リポジトリの中に作業フォルダを作らない)
        a.out_dir = str(work_path(a.out_dir))
    out_dir = getattr(a, "out_dir", None)          # origin・dates には作業フォルダがない
    if a.step in ("page", "photos") and not out_dir:      # 段階81 第2部: 直前の答えが新しい形(ガイド)なら、その最終の文と資料からページを作る(計画を作り直さない)
        from . import guide_answer_page as GAP
        g = GAP.newest(_clock())
        if g:
            if a.step == "photos":
                _out(GAP.ensure_photos(GAP.species(g)))
                return 0
            doc = GAP.make(g, _clock(), candidates=getattr(a, "include_candidate_photos", False))
            if not doc["check"]["ok"]:                   # 指示書 weekend-page-sections 第5部: 確かめに外れたページは公開しない
                print(GAP.sec_cfg()["check"]["stop_line"], file=sys.stderr)
                for e in doc["check"]["errors"]:
                    print(f"- {e['code']}: {e['text']}", file=sys.stderr)
                return 3
            print(doc["line"])
            for ln in doc.get("notes") or []:            # 指示書 page-layout-20261212 §3-1・§3-6: 題(Artifact の題に使う)・ページに出さない作業の記録
                print(ln, file=sys.stderr)
            if getattr(a, "open", False) and hasattr(os, "startfile"):
                os.startfile(doc["path"])
            return 0
    if a.step == "page" and not out_dir:                  # 段階64 第4部 3: 直前の答えが計画の型でない(時期と場所・町・知識)なら、その答えのページ
        from . import answer_page as APG
        now_ = _clock()
        la, lp = APG.load_last(now_), load_last_plan(now_)
        if la and (lp is None or la["saved_at"] >= lp["saved_at"]):
            doc = APG.make(la, now_)
            print(doc["line"])
            for ln in doc.get("notes") or []:            # 2026-12-12 §3-6: ページに出さない作業の記録
                print(ln, file=sys.stderr)
            if getattr(a, "open", False) and hasattr(os, "startfile"):
                os.startfile(doc["path"])
            return 0
    if (a.step in ("page", "photos") or (a.step == "plan" and a.refine)) and not out_dir:      # 段階57 第2部: 「写真つきのページにして」は直前の答えを引き継ぐ。なければ別の内容を作らない
        last = load_last_plan(_clock())
        if last is None:
            print(OF.load()["messages"]["no_recent_plan"], file=sys.stderr)
            return 2
        out_dir = str(restore_workdir(last))
    params = {}
    if out_dir and Path(out_dir, "params.json").exists():
        params = json.loads(Path(out_dir, "params.json").read_text(encoding="utf-8"))
    now = S.parse_now(a.now) if getattr(a, "now", None) else (S.parse_now(params["now"]) if params.get("now") and a.step != "prepare" else None)
    if out_dir is None:
        t = now or _clock()
        out_dir = str(data_path(pol["work_dir"]) / t.strftime("%Y%m%d-%H%M%S"))
    if a.step == "intent":
        from . import intent
        _out({"intent": intent.classify(a.question), "topics": intent.topics(a.question)})
        return 0
    if a.step == "knowledge-answer":
        from . import intent
        today = now.date() if now else date.today()
        text = intent.compose(a.question, month=a.month, today=today)
        if text is None:
            print("カードがありません。公的・研究機関の解説を先に読み、事実を knowledge add で記録してください", file=sys.stderr)
            return 3
        if intent.classify(a.question) == "event":       # 行事の答えは行事用の検査(台帳との照合)。知識カードの検査は当てない
            errs = intent.check_event(text, today)
        else:
            errs = intent.check(text, intent.cards_for(a.question, month=a.month))
        for e in errs:
            print(f"NG  [{e['code']}] {e['detail']}", file=sys.stderr)
        sys.stdout.write(text)
        return 1 if errs else 0
    if a.step == "knowledge":
        from . import knowledge as K
        if a.action == "backup":                         # 段階60 第7部
            from . import knowledge_backup as KB
            rc, lines = KB.backup()
            for line in lines:
                print(line)
            return rc
        if a.action == "narrative":                      # 段階78 第3部 1: カードの文ごとの語りの種類(なぜ今・どこをどう見る・見分け方・次の季節・その他)
            from . import guide_narrative as GN
            rows, n = GN.annotate(K.load())
            K.path().write_text("".join(json.dumps(r, ensure_ascii=False) + chr(10) for r in rows), encoding="utf-8")
            print(f"{n} 枚に語りの種類を足しました(全 {len(rows)} 枚)")
            return 0
        if a.action == "contrasts":                      # 段階82 の続き(本人の判断 2026-11-13 の 1)
            if not a.title or not a.file:
                print("--title <題名> と --file <contrasts の JSON(配列)> が要ります", file=sys.stderr)
                return 1
            try:
                card = K.set_contrasts(a.title, json.loads(Path(a.file).read_text(encoding="utf-8")), at=_clock().isoformat(), place=a.place, note=a.reason)
            except ValueError as ex:
                print(str(ex), file=sys.stderr)
                return 1
            _out({"action": a.action, "title": card["title"], "contrasts": len(card["contrasts"])})
            return 0
        if a.action in ("rename", "retire", "add-fact"):              # 段階80 F(提案5): 題名の変更・取り下げ(データ置き場の控え knowledge/card_changes.jsonl)
            if not a.title:
                print("--title <今の題名> が要ります", file=sys.stderr)
                return 1
            at = _clock().isoformat()
            try:
                if a.action == "rename":
                    card = K.rename(a.title, a.new_title, at=at, place=a.place, note=a.reason)
                elif a.action == "add-fact":
                    card = K.add_fact(a.title, a.fact, a.narrative, at=at, place=a.place, note=a.reason)
                else:
                    card = K.retire(a.title, a.reason, at=at, place=a.place)
            except ValueError as ex:
                print(str(ex), file=sys.stderr)
                return 1
            _out({"action": a.action, "title": card["title"], "place": card.get("place"), "retired": bool(card.get("retired"))})
            return 0
        if a.action == "tag-themes":                     # 段階82 第3部 2: カードの主題にテーマ(苔・滝など)を付ける
            _out(K.tag_themes())
            return 0
        if a.action == "audit-subject":                  # 段階72 第2部 1
            _out(K.subject_audit())
            return 0
        if a.action == "add":
            doc = json.loads(Path(a.file).read_text(encoding="utf-8"))
            bad = 0
            for card in doc if isinstance(doc, list) else [doc]:
                try:
                    K.add(card, strict_subject=True)             # 段階72 第2部 1: 新しく足すカードは主語(subject)が必須
                except ValueError as ex:
                    bad += 1
                    print(f"{card.get('title')}: {ex}", file=sys.stderr)
            return 1 if bad else 0
        rows = (K.search(place=a.place, category=a.category, month=a.month, text=a.text, include_retired=a.include_retired)
                if a.action == "search" else K.load())
        if a.action == "show":
            rows = [r for r in rows if r["title"] == a.title]
            _out(rows)
            return 0 if rows else 2
        _out([{k: r.get(k) for k in ("title", "category", "place")} | {"source": r["source"]["name"]}
              | ({"retired": True, "retired_reason": r.get("retired_reason")} if r.get("retired") else {}) for r in rows])   # 段階85 第4部 4: 取り下げの印
        return 0
    if a.step == "combo":
        from . import combo
        res = combo.find(a.a, a.b)
        _out({**res, "lines": combo.lines(res)})
        return 0
    if a.step == "dates":
        got = AP.default_periods(a.question, _clock())
        _out({"defaulted": got["defaulted"], "periods": [[d.isoformat() for d in ds] for ds in got["periods"]] if got["periods"] else None})
        return 0
    if a.step == "place-alias":
        from . import place_answer as PA
        PA.add_alias(a.add, a.official)
        return 0
    if a.step == "sources":                              # 段階62 第1部 5
        from . import source_list
        if a.approval:
            from . import approval_list
            sys.stdout.flush(); sys.stdout.buffer.write(approval_list.render().encode("utf-8"))
            return 0
        if a.explain:
            print(source_list.explain(a.explain))
            return 0
        print(source_list.text(with_review=a.review), end="")
        return 0
    if a.step == "compare":                              # 段階58 第5部: 履歴がなければ作らない
        from . import compare
        text, urls = compare.table(_clock())
        if text is None:
            print(OF.load()["messages"]["no_recent_plan"], file=sys.stderr)
            return 2
        print(text + ("\n" + AP.load_policy()["compare"]["sources_heading"] + "\n" + "\n".join(urls) if urls else ""))
        return 0
    if a.step == "origin":                               # 段階57 第8部
        if a.add:
            if a.lat is None or a.lon is None or not a.qid:
                print("--lat --lon --qid が要ります", file=sys.stderr)
                return 2
            _out(origins.add_to_cache(a.add, a.lat, a.lon, a.qid, a.prefecture))
            return 0
        last = load_last_plan(_clock()) if a.follow_up else None
        _out(origins.choose(a.question, a.follow_up, (last or {}).get("origin")))
        return 0
    if a.step == "answer":                               # 段階63a 第1部: 一発コマンド
        from . import answer_run as AR
        pol_text = Path(a.polished).read_text(encoding="utf-8") if a.polished else None
        res = AR.run(a.question, now=now, workdir=Path(a.out_dir) if a.out_dir else None, polished=pol_text)
        AR.print_result(res, sys.stdout, sys.stderr, as_json=a.json)
        from . import guide_brief as GB
        if GB.answer_form() == "guide":                  # 段階75: 新しい形に切り替えたとき(既定は今までの形)。答えの本文は変えない
            print("答えの形: guide。docs/guide-mode.md の手順(ask brief → 書く → ask verify --brief)で答えてください", file=sys.stderr)
        return 0
    if a.step == "brief":                                # 段階75 第1部
        from . import guide_brief as GB
        q = a.question or a.question_pos
        if not q:
            print("質問の文がありません", file=sys.stderr)
            return 2
        if a.origin is not None and origins.from_argument(a.origin) is None:      # 2026-12-01: 表に無い出発地は推測しない(資料を作らない)
            print(f"出発地「{a.origin}」は出発地の表にありません(横浜・東京・data/ask/origins.yaml・data/guide/places.yaml・ask origin --add で足した所・「緯度,経度」)", file=sys.stderr)
            return 2
        origin = origins.argument_or_none(a.origin)       # 既定(東京。2026-12-14 から。以前は横浜)と同じ名前は、省いたのと同じ(2026-12-01 返事 3 イ)
        doc = GB.build_refreshed(q, now=now or _clock(), prev=a.prev, origin=origin, no_refresh=a.no_refresh)     # 段階85 第1部: 候補の現況のページを読み直してから
        jp, mp = GB.save(doc)
        print(doc["id"])
        print(jp)
        print(mp)
        step = GB.next_step_line(doc)                     # 2026-12-03 第1部 1: 4 行目「次にすること」(1〜3 行目は今までどおり)
        if step:
            print(step)
        return 0
    if a.step == "research":                             # 段階78 第4部
        from . import research as RS
        if a.action == "list":
            _out(RS.listing())
            return 0
        if a.action in ("pending", "seen"):              # 指示書 open-question-breadth の続き 第1部
            from . import pending_sources as PS
            if a.action == "seen":
                if not a.url:
                    print("id か URL がありません", file=sys.stderr)
                    return 2
                r = PS.seen(a.url, brief=a.brief, now=now)
                if r is None:
                    print("一覧にありません", file=sys.stderr)
                    return 1
                _out(r)
                return 0
            if not a.file:
                print("--file <JSON> が要ります", file=sys.stderr)
                return 2
            from . import guide_brief as GB
            try:
                q = GB.load(a.brief).get("question") if a.brief else None   # --brief を省くときは、1 件ごとに question を書く
            except (OSError, ValueError):
                q = None
            doc = json.loads(Path(a.file).read_text(encoding="utf-8"))
            res = PS.add(doc if isinstance(doc, list) else [doc], brief=a.brief, question=q, now=now)
            _out(res)
            return 1 if res["rejected"] and not (res["added"] or res["updated"]) else 0
        if not a.brief:
            print("--brief <資料の id> が要ります", file=sys.stderr)
            return 2
        if a.action == "unread":                         # 2026-12-07 夜 第7部 7-2: 読めなかった情報源(--place に対象の名前。URL は記録だけ)
            if not a.place:
                print("--place <読めなかった対象の名前> が要ります", file=sys.stderr)
                return 2
            r = RS.note_unread(a.brief, a.place, url=a.url, reason=a.unread_reason, now=now)
            from . import guide_brief as GB
            try:
                doc = GB.load(a.brief)
                doc["unread_sources"] = {"items": r["unread"], "line": r["line"]}
                GB.save(doc)                              # 資料に決まった文を入れる(照合はこの文を確かめる)
            except (OSError, ValueError):
                pass
            _out(r)
            return 0
        if a.action == "fetch":
            if not a.url:
                print("URL がありません", file=sys.stderr)
                return 2
            r = RS.fetch(a.url, a.brief, now=now, publisher=a.publisher)
            if not r["ok"]:
                print(f"読みませんでした: {r.get('reason')}", file=sys.stderr)
                return 1
            lim = RS.cfg()["max_text_chars"]
            tail = f"\n…(続きは {r['path']})\n" if len(r["text"]) > lim else "\n"
            sys.stdout.flush(); sys.stdout.buffer.write((r["text"][:lim] + tail).encode("utf-8"))
            return 0
        if a.action == "searched":                       # 指示書 current-status 第 4・6 部: 今年の現況を調べた印(取れた・取れなかった)
            from . import current_status as CS
            if not a.place:
                print("--place <名所> が要ります", file=sys.stderr)
                return 2
            a.place = CS.target_place(a.brief, a.place)  # 2026-12-16: 見出しの名前(「東京から行ける範囲の冬桜」)でも閉じる
            if not a.none_reason:                        # 指示書 weekend-page-sections 第8部: 開いた質問は、手元の都県の外も探してから印を付ける
                why = CS.open_breadth_unspread(a.brief, a.place)
                if why:
                    print(why, file=sys.stderr)
                    return 2
            try:
                _out(CS.note_searched(a.brief, a.place, found=not a.none_reason, reason=a.none_reason, now=now))
            except (OSError, ValueError) as ex:
                print(f"資料を読めません: {ex}", file=sys.stderr)
                return 2
            return 0
        from . import guide_brief as GB
        try:
            q = GB.load(a.brief).get("question")
        except (OSError, ValueError):
            q = None
        doc = json.loads(Path(a.file).read_text(encoding="utf-8")) if a.file else []
        res = RS.record(doc if isinstance(doc, list) else (doc.get("places") or [doc]), a.brief, question=q, now=now)
        _out(res)
        return 1 if res["rejected"] and not res["written"] else 0
    if a.step == "gaps":                                 # 段階78 第5部
        from . import gaps as GP
        rows = GP.summary()
        if a.json:
            _out(rows)
        else:
            sys.stdout.flush(); sys.stdout.buffer.write(GP.render(rows).encode("utf-8"))
        return 0
    if a.step == "verify" and a.brief:                   # 段階75 第3部: ガイドの答えの裏取り
        from . import guide_verify as GV
        if not a.draft:
            print("下書きのファイルがありません", file=sys.stderr)
            return 2
        res = GV.run(Path(a.draft).read_text(encoding="utf-8"), a.brief, now=now or _clock())
        if res["status"] == "FAIL":                      # 段階85 第5部: 合格・従来形のときは結果の行を出さない(2>&1 で送る文に混ざり、答えが 2 回出ていた)
            sys.stderr.write(GV.report(res))
        else:                                            # 2026-12-11: 咲く前の場所の警告だけは、合格のときも標準エラーに 1 行ずつ(終了コードは変えない)
            for w in res.get("not_yet_warnings") or []:
                print(w, file=sys.stderr)
            for t in res.get("trimmed") or []:           # [仮] 2026-12-25: 外した行と理由(標準エラーだけ。答えの文には書かない)
                print(f"外した行: {t['line']}行目 {t['place'] or t['text']}({'・'.join(t['codes'])})", file=sys.stderr)
        if res["text"]:
            sys.stdout.flush(); sys.stdout.buffer.write(res["text"].encode("utf-8"))
        return 1 if res["status"] == "FAIL" else 0
    if a.step == "verify" and not a.text:
        ap.error("ask verify: --text が要ります(段階75 の形は <下書き> --brief <id>)")
    if a.step == "checks":                               # 段階63a 第5部
        from . import answer_run as AR
        rows = AR.read_log()
        if a.json:
            _out(rows)
        else:
            sys.stdout.write(AR.report(rows))
        return 0
    if a.step == "warm":                                 # 段階63b 第3部: 今日の準備(答えは作らない)
        from . import warm as WM
        t = now or _clock()
        if a.mark:
            n = WM.mark(a.mark, t, failed=a.failed)
            _out({"marked": n})
            return 0
        rows = WM.targets(t)
        from . import seasonal_obs as SO                 # 段階83 第2部: 観察記録の集計(有効期間 90 日)の取り直しの要る数
        so = SO.status(t)
        _out({"now": t.isoformat(), "count": len(rows), "pages": rows,
              **({"inat_seasonal": {"missing": so["missing"], "how": SO.load_policy()["warm_how"]}} if so["missing"] else {})})
        return 0
    if a.step == "vc-record":
        from . import page_cache as PC
        from . import visitor_centers as VC
        batch = json.loads(Path(a.batch).read_text(encoding="utf-8"))
        batch = batch if isinstance(batch, list) else [batch]
        out = VC.record_reports(batch)
        bad = {r["index"] for r in out["rejected"]}
        PC.note([{"url": r.get("url"), "ok": True, "kind": "visitor_center"} for i, r in enumerate(batch) if i not in bad and isinstance(r, dict)], _clock())
        _out(out)
        return 1 if out["rejected"] else 0
    if a.step == "record-unverified":                    # 段階72 第5部
        from . import unverified as U
        if a.verify:
            ok = U.verify(a.verify, a.prefecture, now=now)
            _out({"verified": ok, "name": a.verify})
            return 0 if ok else 1
        if not a.batch:
            print("--batch か --verify を指定してください", file=sys.stderr)
            return 2
        out = U.record(json.loads(Path(a.batch).read_text(encoding="utf-8")), now=now)
        _out(out)
        return 1 if out["rejected"] else 0
    if a.step == "coverage":                             # 段階72 第4部 1
        from . import coverage as CV
        sys.stdout.flush(); sys.stdout.buffer.write(CV.table().encode("utf-8"))
        return 0
    if a.step == "photo-review":                         # 段階82 第4部
        from . import guide_photos as GPh
        if a.action == "list":
            rows = [{"name": r["name"], "taxon_id": r["taxon_id"], "path": r["path"], "photo_page": r["meta"].get("photo_page"),
                     "source": r["meta"].get("source") or "inaturalist", "verdict": (r["check"] or {}).get("verdict"),
                     "reason": (r["check"] or {}).get("reason")} for r in GPh.cached_photos()]
            if a.unchecked:
                rows = [r for r in rows if not r["verdict"]]
            _out({"count": len(rows), "photos": rows})
            return 0
        tbl = GPh.load_table()
        if a.action == "none":
            try:
                _out({"name": a.name, "taxon_id": GPh.mark_no_photo(a.name, a.reason or "", today=_clock().date()), "no_photo": True})
            except ValueError as e:
                print(str(e), file=sys.stderr)
                return 2
            return 0
        hits = [r for r in GPh.cached_photos() if r["name"] == a.name]
        if not a.name or not a.verdict or not hits:
            print("--name(キャッシュに写真がある和名)と --verdict が要る", file=sys.stderr)
            return 2
        _out(GPh.set_check(hits[0]["taxon_id"], a.verdict, a.reason, today=_clock().date()) | {"in_table": a.name in tbl})
        return 0
    if a.step == "photo-reply":                          # 段階82 第4部 4.5
        from . import guide_answer_page as GAP
        try:
            text = GAP.photo_reply(a.name, a.url, _clock())
        except GAP.ReplyError as e:
            print(str(e), file=sys.stderr)
            return 2
        sys.stdout.flush(); sys.stdout.buffer.write((text.rstrip("\n") + "\n").encode("utf-8"))
        return 0
    if a.step == "page-reply":                           # 段階81 の続き 1
        from . import guide_answer_page as GAP
        try:
            text = GAP.page_reply(a.url, _clock())
        except GAP.ReplyError as e:
            print(str(e), file=sys.stderr)
            return 2
        sys.stdout.flush(); sys.stdout.buffer.write((text.rstrip("\n") + "\n").encode("utf-8"))
        return 0
    if a.step == "audit":                                # 段階85 第3部
        from . import audit as AU
        import re as _re
        sps = [x for x in _re.split(r"[,、・]", a.species or "") if x] or None
        qs = AU.questions(species=sps, kinds=tuple(x for x in a.kinds.split(",") if x))
        res = AU.run(qs, now=now or _clock(), progress=lambda i, n, r: print(f"{i}/{n} {r['question']} 対象 {r.get('expected')}・入らなかった {len(r.get('missing') or [])}", file=sys.stderr))
        if a.json_out:
            Path(a.json_out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        sys.stdout.flush(); sys.stdout.buffer.write(AU.render(res).encode("utf-8"))
        return 1 if any(m["reason"] == "other" for r in res for m in r.get("missing") or []) else 0
    if a.step == "source-urls":                          # 段階85 第2部
        from . import sources_reply as SR
        text = SR.reply(now or _clock())
        sys.stdout.flush(); sys.stdout.buffer.write((text.rstrip(chr(10)) + chr(10)).encode("utf-8"))
        return 0
    if a.step == "final-check":                          # 段階69 第1部
        from . import final_check as FC
        msg = Path(a.text).read_text(encoding="utf-8") if a.text else sys.stdin.read()
        ans = Path(a.answer).read_text(encoding="utf-8") if a.answer else None
        r = FC.run(msg, answer=ans, now=now)
        sys.stdout.flush(); sys.stdout.buffer.write(r["text"].encode("utf-8"))
        return 0
    if a.step == "unsupported":                          # 段階57 第1部: 1 行の案内と、確実にできる別のことだけ
        plan = {}
        if a.out_dir and Path(a.out_dir, "answer_plan.json").exists():
            plan = json.loads(Path(a.out_dir, "answer_plan.json").read_text(encoding="utf-8"))
        print("\n".join(OF.unsupported_reply(a.what, plan.get("offers") or [])))
        return 0
    if a.step == "verify" and a.generic and a.question and not a.clarify:
        from . import intent
        if intent.classify(a.question) == "event":       # 行事の答え: 行事用の検査(台帳との照合)。名所の候補数の下限は当てない
            text = Path(a.text).read_text(encoding="utf-8")
            today = now.date() if now else date.today()
            errs = intent.check_event(text, today)
            for e in errs:
                print(f"NG  [{e['code']}] {e['detail']}", file=sys.stderr)
            final = text
            if errs:                                     # 通らなければ、台帳から作った答え(それも通らなければ 1 行)
                made = intent.compose(a.question, today=today)
                final = made if made and not intent.check_event(made, today) else intent.event_none_line(a.question) + "\n"     # 段階62 第1部 2: 利用者の語で範囲を書く
            fp = Path(a.text).with_name("final.txt")
            fp.write_text(final, encoding="utf-8")
            print(("合格: " if not errs else "不合格(台帳から作った答えを書きました): ") + str(fp))
            return 1 if errs else 0
    if a.step == "verify" and a.generic:                 # 段階39 B-1: facts を持たない経路。出す前に必ず通す。落ちた行は利用者に見せない
        text = Path(a.text).read_text(encoding="utf-8")
        offers_ok = None
        if a.theme:
            from . import guide as _G
            _pol = _G.load_policy()
            _themes, _ = _G.themes_for_words([a.theme], _pol)
            wf = a.theme in (_pol.get("wildflower") or {}).get("words", [])
            offers_ok = OF.all_texts() if wf or OF.guide_themes_supported(_themes) else []
        r = V.generic_check(text, offers=offers_ok, clarify=a.clarify)
        for e in r["errors"]:
            print(f"NG  [{e['code']}] {e.get('line') or '(全体)'}: {e['detail']}", file=sys.stderr)
        final = text if r["ok"] else V.generic_strip(text, r)
        fp = Path(a.text).with_name("final.txt")
        fp.write_text(final, encoding="utf-8")
        print(("合格: " if r["ok"] else "不合格(通らない行を除いた答えを書きました): ") + str(fp))
        return 0 if r["ok"] else 1
    flow = Flow(out_dir, now=now)
    try:
        if a.step in ("prepare", "facts"):
            subjects = a.subject or params.get("subjects") or pol["default_subjects"]
            region = a.region if a.region is not None else (params.get("region") or pol.get("default_region"))     # 指定がなければ登録済みの全範囲
            origin = a.origin or params.get("origin")
            dates = parse_dates(a.when, flow.now) if a.when else ([date.fromisoformat(x) for x in params["dates"]] if params.get("dates")
                                                                  else parse_dates(None, flow.now))
            if a.step == "prepare":
                _out(flow.prepare(subjects, region, dates, origin))
                return 0
            log = json.loads(Path(a.fetch_log).read_text(encoding="utf-8")) if a.fetch_log else {}
            periods = None
            if a.periods:
                periods = [[date.fromisoformat(x) for x in chunk.split(",")] for chunk in a.periods.split(";")]
                dates = periods[0]
            _out(flow.facts(subjects, region, dates, origin, fetch_log=log, periods=periods))
            return 0
        if a.step == "inat-refresh":
            out = flow.inat_refresh(http_get=http_get)
            _out(out)
            return 0
        if a.step == "record":
            out = flow.record(a.batch)
            _out(out)
            return 1 if out.get("rejected") else 0
        if a.step == "plan":
            if not a.out_dir and not a.refine:
                print("--out-dir が要ります(--refine のときだけ省けます)", file=sys.stderr)
                return 2
            if a.area or a.area_question:
                from . import areas as AR
                doc = flow.area_plan(a.area or AR.from_question(a.area_question), a.subject)
                _out(AP.explain(doc, a.explain) if a.explain else doc)
                return 0
            try:
                doc = flow.plan(subject=a.subject, override=a.override, reason=a.reason, replace=a.replace, refine=a.refine)
            except ValueError as ex:
                print(str(ex), file=sys.stderr)
                return 2
            _out(AP.explain(doc, a.explain) if a.explain else doc)
            return 0
        if a.step == "import-csv":
            from . import official_csv as CSV
            cfg = pol["official_csv"]["yamanashi"]
            recs = CSV.to_records(CSV.parse(Path(a.csv).read_text(encoding="utf-8")), csv_url=a.csv_url, updated=a.updated,
                                  prefecture=cfg["prefecture"], publisher=cfg["publisher"], label=cfg["label"])
            for r in recs:
                if r["name"] in cfg["spot_map"]:
                    r["spot"] = cfg["spot_map"][r["name"]]
            bp = Path(out_dir) / "reads_csv.json"
            bp.write_text(json.dumps(recs, ensure_ascii=False), encoding="utf-8")
            out = flow.record(bp)
            _out({k: out.get(k) for k in ("written", "duplicates")} | {"rejected": len(out.get("rejected") or []), "submitted": len(recs)})
            return 1 if out.get("rejected") else 0
        if a.step == "place":
            from . import place_answer as PA
            facts_doc = flow._load("facts.json", None)
            if not facts_doc:
                print("先に facts を実行してください", file=sys.stderr)
                return 2
            names = a.name or PA.extract_names(a.question)
            res = PA.plan_for(names, a.subject, facts_doc)
            _out({"found": [{"query": x["query"], "name": x["candidate"]["name"], "section": x["section"]} for x in res["found"]], "missing": res["missing"]})
            return 0
        if a.step == "skeleton":
            from . import skeleton as SK
            facts_doc = flow._load("facts.json", None)
            plan_doc = flow._load("answer_plan.json", None)
            if not facts_doc or not plan_doc:
                print("先に facts と plan を実行してください", file=sys.stderr)
                return 2
            text = SK.compose(facts_doc, plan_doc, OF.texts(plan_doc.get("offers")), defaulted_date=a.defaulted_date)
            (Path(out_dir) / "skeleton.txt").write_text(text, encoding="utf-8")       # 段階60 第2部: 事実の一致検査の基準
            sys.stdout.write(text)
            return 0
        if a.step == "refresh":
            facts_doc = flow._load("facts.json", None)
            plan_doc = flow._load("answer_plan.json", None)
            if not facts_doc or not plan_doc:
                print("先に facts と plan を実行してください", file=sys.stderr)
                return 2
            _out({"pages": AP.refresh_targets(facts_doc, plan_doc, fetched_today(flow.now))})
            return 0
        if a.step == "photos":
            _out(flow.photos())
            return 0
        if a.step == "page":
            try:
                doc = flow.page(answer_path=a.answer)
            except PageUnsupported as ex:
                print(str(ex), file=sys.stderr)
                return 2
            for line in doc["errors"]:
                print(line, file=sys.stderr)
            print(doc["line"])
            for ln in doc.get("notes") or []:            # 2026-12-12 続き(§5): ページに出さない作業の記録
                print(ln, file=sys.stderr)
            if a.open:
                if hasattr(os, "startfile"):
                    os.startfile(doc["path"])
                else:
                    import webbrowser
                    webbrowser.open(Path(doc["path"]).as_uri())
            return 0 if doc["ok"] else 1
        if a.step == "polish-check":
            from . import polish as PL
            msg = PL.cfg()["messages"]
            sk = Path(a.skeleton).read_text(encoding="utf-8") if a.skeleton else None
            use, final, fr, verrs = flow.polish_check(Path(a.text).read_text(encoding="utf-8"), sk, generic=a.generic, question=a.question, place=a.place)
            for e in fr["errors"]:
                print(f"NG  [{e['code']}] {e['detail']}", file=sys.stderr)
            for e in verrs:
                print(f"NG  [verify] {e}", file=sys.stderr)
            if use == "polished":
                print(msg["ok"] + ": " + str(Path(out_dir) / "final.txt"))
                return 0
            if use == "retry":
                print(msg["retry"])
                return 1
            print(msg["fallback"] + ": " + str(Path(out_dir) / "final.txt"))
            return 3
        if a.step == "verify":
            gaz = [n for g in a.gazetteer for n in load_gazetteer_file(g)]
            r, _final = flow.verify(Path(a.text).read_text(encoding="utf-8"), gaz, reply=a.reply, place=a.place)
            for line in V.report_lines(r):
                print(line, file=sys.stderr)
            name = "final_reply.txt" if a.reply else "final.txt"
            print(("合格: " if r["ok"] else "不合格(通らない文を除いた答えを書きました): ") + str(Path(out_dir) / name))
            return 0 if r["ok"] else 1
    finally:
        flow.save_calls()
    return 2


if __name__ == "__main__":
    from .call_log import run_logged          # 2026-12-02: 呼び出しをデータ置き場に残す(Codex のフックの判定。出力・終了コードは変えない)
    sys.exit(run_logged("ikimonobiyori.ask", main))
