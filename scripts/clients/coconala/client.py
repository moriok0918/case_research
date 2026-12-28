#!/usr/bin/env python3
"""ココナラ募集の公開ページをAPI風に読む試作クライアント。

仕組み: 募集一覧ページのHTMLに埋め込まれた window.__NUXT__ ペイロードを
Nodeのvmサンドボックスで評価し、state.pages.requests.search を取り出す。
ログイン・Cookieは使わない。公開ページのみ。

使い方:
  python3 client.py                      # 募集中・新着順 1ページ目(40件)の要約
  python3 client.py --keyword 仕分け      # キーワード検索
  python3 client.py --pages 3 --json     # 3ページ分をJSONで出力

注意: サイト仕様変更で壊れる。取得頻度は低く保つこと(定期観測は1日1回程度)。
robots.txt(2026-12-28確認)で /requests は禁止対象に含まれていない。
"""
import argparse
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

BASE = "https://coconala.com/requests"
UA = "Mozilla/5.0 (case-research prototype; personal use)"
JST = timezone(timedelta(hours=9))

NODE_EXTRACT = r"""
const fs = require("fs"), vm = require("vm");
const html = fs.readFileSync(0, "utf8");
const m = html.match(/<script>(window\.__NUXT__=[\s\S]*?)<\/script>/);
if (!m) { console.error("NUXT payload not found"); process.exit(1); }
const ctx = { window: {} };
vm.createContext(ctx);
vm.runInContext(m[1], ctx, { timeout: 5000 });
const n = ctx.window.__NUXT__;
const search = n.state.pages.requests.search;
const cats = {};
const walk = (o) => {
  if (Array.isArray(o)) o.forEach(walk);
  else if (o && typeof o === "object") {
    if (o.id != null && typeof o.name === "string") {
      cats[o.id] = o.name;
    }
    Object.values(o).forEach(walk);
  }
};
walk(n.state.master && n.state.master.masterCategories);
process.stdout.write(JSON.stringify({ total: search.total, page: search.page,
  limit: search.limit, requests: search.requestsList, categories: cats }));
"""


def fetch_page(page: int, keyword: str | None) -> dict:
    params = {"recruiting": "true", "page": str(page)}
    if keyword:
        params["keyword"] = keyword
    url = BASE + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        html = r.read().decode("utf-8", "replace")
    proc = subprocess.run(["node", "-e", NODE_EXTRACT], input=html,
                          capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        raise RuntimeError(f"payload parse failed: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def normalize(raw: dict, categories: dict) -> dict:
    def ts(v):
        return datetime.fromtimestamp(v, JST).isoformat() if v else None
    return {
        "id": raw["requestId"],
        "title": raw["title"],
        "url": f"https://coconala.com/requests/{raw['requestId']}",
        "category": categories.get(str(raw.get("childMasterCategoryId"))),
        "parent_category_id": raw.get("parentMasterCategoryId"),
        "child_category_id": raw.get("childMasterCategoryId"),
        "min_budget": raw.get("minBudget"),
        "max_budget": raw.get("maxBudget"),
        "budget_consultation": raw.get("budgetConsultation"),
        "proposal_count": raw.get("proposalCount"),
        "created_at": ts(raw.get("created")),
        "deadline_at": ts(raw.get("recruitmentDeadline")),
        "finished": raw.get("isRecruitmentFinished"),
        "content": raw.get("requestContent"),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--keyword", default=None)
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--json", action="store_true", help="JSONで出力")
    args = ap.parse_args()

    items, total = [], None
    for page in range(1, args.pages + 1):
        data = fetch_page(page, args.keyword)
        total = data["total"]
        items.extend(normalize(r, data["categories"]) for r in data["requests"])
        if len(items) >= total:
            break

    if args.json:
        print(json.dumps({"total": total, "count": len(items), "items": items},
                         ensure_ascii=False, indent=2))
    else:
        print(f"募集中 total={total}件 / 取得={len(items)}件"
              + (f" / keyword={args.keyword}" if args.keyword else ""))
        for it in items[:10]:
            budget = "見積り" if it["budget_consultation"] else \
                f"{it['min_budget']:,}〜{it['max_budget']:,}円"
            print(f"- [{it['created_at'][:10]}] {it['title'][:50]}"
                  f" | {budget} | 応募{it['proposal_count']}人 | {it['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
