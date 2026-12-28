#!/usr/bin/env python3
"""クラウドワークス公開案件をAPI風に読む試作クライアント。

仕組み: 検索ページHTMLの <div id="vue-container" data="..."> に埋め込まれた
JSON(searchResult.job_offers)を取り出す。ログイン・Cookieは使わない。

使い方:
  python3 client.py                      # 募集中・新着順 1ページ目(50件)の要約
  python3 client.py --keyword 仕分け      # キーワード検索
  python3 client.py --pages 2 --json     # 2ページ分をJSONで出力

注意: サイト仕様変更で壊れる。取得頻度は低く保つこと(定期観測は1日1回程度)。
robots.txt(2026-12-28確認)で /public/jobs は禁止対象に含まれていない
(/api/ は禁止、/api/v3/public/ のみ許可。本クライアントはページHTMLのみ読む)。
一覧ペイロードには応募人数とカテゴリ名が含まれない(カテゴリIDのみ)。
"""
import argparse
import html as html_mod
import json
import re
import sys
import urllib.parse
import urllib.request

BASE = "https://crowdworks.jp/public/jobs/search"
UA = "Mozilla/5.0 (case-research prototype; personal use)"


def fetch_page(page: int, keyword: str | None) -> dict:
    params = {"hide_expired": "true", "order": "new", "page": str(page)}
    if keyword:
        params["search[keywords]"] = keyword
    url = BASE + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        text = r.read().decode("utf-8", "replace")
    m = re.search(r'<div id="vue-container" data="', text)
    if not m:
        raise RuntimeError("vue-container payload not found")
    end = text.find('">', m.end())
    data = json.loads(html_mod.unescape(text[m.end():end]))
    return data["searchResult"]


def normalize(raw: dict) -> dict:
    jo, payment = raw["job_offer"], raw["payment"]
    kind = next(iter(payment), None)
    pay = payment.get(kind, {}) if kind else {}
    return {
        "id": jo["id"],
        "title": jo["title"],
        "url": f"https://crowdworks.jp/public/jobs/{jo['id']}",
        "category_id": jo.get("category_id"),
        "payment_type": kind.replace("_payment", "") if kind else None,
        "min_budget": pay.get("min_budget", pay.get("min_hourly_wage")),
        "max_budget": pay.get("max_budget", pay.get("max_hourly_wage")),
        "released_at": jo.get("last_released_at"),
        "expired_on": jo.get("expired_on"),
        "status": jo.get("status"),
        "skills": jo.get("skills"),
        "description_digest": jo.get("description_digest"),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--keyword", default=None)
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--json", action="store_true", help="JSONで出力")
    args = ap.parse_args()

    items, total = [], None
    for page in range(1, args.pages + 1):
        sr = fetch_page(page, args.keyword)
        total = sr["page"]["total_entries"]
        items.extend(normalize(r) for r in sr["job_offers"])
        if len(items) >= total:
            break

    if args.json:
        print(json.dumps({"total": total, "count": len(items), "items": items},
                         ensure_ascii=False, indent=2))
    else:
        print(f"募集中 total={total}件 / 取得={len(items)}件"
              + (f" / keyword={args.keyword}" if args.keyword else ""))
        for it in items[:10]:
            if it["min_budget"] is None and it["max_budget"] is None:
                budget = "相談"
            else:
                budget = f"{it['min_budget'] or 0:,.0f}〜{it['max_budget'] or 0:,.0f}円"
                if it["payment_type"] == "hourly":
                    budget += "/時"
            print(f"- [{(it['released_at'] or '')[:10]}] {it['title'][:50]}"
                  f" | {budget} | {it['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
