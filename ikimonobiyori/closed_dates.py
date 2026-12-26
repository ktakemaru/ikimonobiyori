"""年つきの休園日(「2026年12月28日～2027年1月4日」)で、最後の日を過ぎたものを一覧にする(2026-12-26 指示書 newyear 第5部)。

年つきの期間はその年にしか効かない(closures)ので、過ぎたら次の年の公式の案内を読み直して書き直す。ここは知らせるだけ
(通信しない・データを直さない・いつも終了コード 0)。手順と公式ページの一覧は docs/operations.md の「年末年始の休園日の読み直し」。

  python -X utf8 -m ikimonobiyori.closed_dates [--today YYYY-MM-DD] [--all]
tools/check_setup.py にも同じ結果を「注意」で出す。"""
import argparse
import sys
from datetime import date

from . import closures

FIELDS = ("closed", "hours")


def rows():
    """休園日・開館時間の決まりのうち年つきの期間 → [{name, field, last, text, url, checked_on, where}](最後の日の順)。"""
    from . import page_tiers as PT
    src = [(s.get("name"), k, s[k], "data/observations/spots.yaml") for s in PT._spots().values() for k in FIELDS if isinstance(s.get(k), dict)]
    src += [(x.get("name"), "closed", x, "data/ask/guide_mode.yaml(page_tiers.closed_days.places)") for x in (PT.policy().get("closed_days") or {}).get("places") or []]
    src += [(x.get("name"), "open", x, "data/ask/guide_mode.yaml(page_tiers.year_end_open.places)") for x in (PT.policy().get("year_end_open") or {}).get("places") or []]
    out = []
    for name, field, v, where in src:
        ends = [date(r["year"] + (r["end"] < r["start"]), *r["end"]) for r in closures.parse(v.get("text") or "")["rules"] if r["kind"] == "range" and r.get("year")]
        if ends:
            out.append({"name": name, "field": field, "last": max(ends).isoformat(), "text": v["text"], "url": v.get("url"), "checked_on": v.get("checked_on"), "where": where})
    return sorted(out, key=lambda r: (r["last"], r["name"]))


def expired(today=None, data=None):
    """最後の日が today より前のもの。"""
    today = (today or date.today()).isoformat()
    return [r for r in (rows() if data is None else data) if r["last"] < today]


def line(r):
    return f"{r['name']}: 「{r['text']}」({r['last']} まで。{r['where']}) {r['url'] or ''}".rstrip()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="closed_dates")
    ap.add_argument("--today", help="この日で見る(省くと今日)")
    ap.add_argument("--all", action="store_true", help="過ぎていないものも出す")
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else date.today()
    if a.all:
        for r in rows():
            print(line(r))
        return 0
    hit = expired(today)
    for r in hit:
        print(line(r))
    print(f"年つきの休園日で過ぎたもの: {len(hit)} 件" + ("(次の年の公式の案内を読み直してください。手順は docs/operations.md の「年末年始の休園日の読み直し」)" if hit else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
