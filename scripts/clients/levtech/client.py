#!/usr/bin/env python3
"""レバテックフリーランス副業・複業案件をAPI風に読む試作クライアント。

仕組み: 一覧ページはサーバー描画で、案件カード(data-testid="e2e-project-card")
がHTMLに含まれるため、カード単位でタイトル・単価・特徴ラベル・スキルを取り出す。
埋め込みJSONはない。ログイン・Cookieは使わない。公開分のみ
(週4日以下は非公開案件があり一部のみ表示、とサイトに明記)。

使い方:
  python3 client.py                      # 副業一覧 1ページ目の要約
  python3 client.py --keyword 仕分け      # キーワード検索(週3日以下条件)
  python3 client.py --pages 2 --json     # 2ページ分をJSONで出力

注意: サイト仕様変更で壊れる。取得頻度は低く保つこと(定期観測は1日1回程度)。
robots.txt(2026-12-28確認)で /project/sidejob/ は禁止対象に含まれていない。
"""
import argparse
import json
import re
import sys
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (case-research prototype; personal use)"


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def page_url(page: int, keyword: str | None) -> str:
    if keyword:
        params = {"order": "3", "keyword": keyword, "sala": "7",
                  "weekWorkDays[]": "3", "page": str(page)}
        return "https://freelance.levtech.jp/project/search/?" + \
            urllib.parse.urlencode(params)
    base = "https://freelance.levtech.jp/project/sidejob/"
    return base if page == 1 else f"{base}?page={page}"


def parse_cards(html: str) -> list[dict]:
    items, seen = [], set()
    for chunk in html.split('data-testid="e2e-project-card"')[1:]:
        m = re.search(r'href="/project/detail/(\d+)/"', chunk)
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        text = re.sub(r"<svg.*?</svg>", "", chunk, flags=re.S)
        lines = [l.strip() for l in
                 re.sub(r"<[^>]+>", "\n", text).splitlines() if l.strip()]
        title = next((l for l in lines if "フリーランス求人・案件" in l), None)
        price = next((l for l in lines if re.fullmatch(r"[\d,]+円", l)), None)
        unit = "月" if "／月" in lines else ("時" if "／時" in lines else None)
        features = [l for l in lines if l in (
            "フルリモート", "一部リモート", "オンライン商談OK", "副業・複業",
            "長期案件") or re.fullmatch(r"週\d日", l)]
        items.append({
            "id": int(m.group(1)),
            "title": title,
            "url": f"https://freelance.levtech.jp/project/detail/{m.group(1)}/",
            "price_cap": int(price.replace(",", "").replace("円", ""))
                         if price else None,
            "price_unit": unit,
            "features": features,
            "is_new": "New" in lines[:3],
        })
    return items


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--keyword", default=None)
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--json", action="store_true", help="JSONで出力")
    args = ap.parse_args()

    items, total = [], None
    for page in range(1, args.pages + 1):
        html = fetch(page_url(page, args.keyword))
        if total is None:
            m = re.search(r"([\d,]+)\s*件", re.sub(r"<[^>]+>", " ", html))
            total = int(m.group(1).replace(",", "")) if m else None
        page_items = parse_cards(html)
        items.extend(page_items)
        if not page_items:
            break

    if args.json:
        print(json.dumps({"total": total, "count": len(items), "items": items},
                         ensure_ascii=False, indent=2))
    else:
        print(f"表示 total={total}件 / 取得={len(items)}件"
              + (f" / keyword={args.keyword}" if args.keyword else ""))
        for it in items[:10]:
            price = f"〜{it['price_cap']:,}円/{it['price_unit']}" \
                if it["price_cap"] else "単価表示なし"
            print(f"- {it['title'][:50] if it['title'] else '?'}"
                  f" | {price} | {' '.join(it['features'])} | {it['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
