#!/usr/bin/env python3
"""クラウドワークス公開案件をAPI風に読む試作クライアント。

仕組み: 公開ページHTMLに埋め込まれたJSONを取り出す。ログイン・Cookieは使わない。
- 検索ページ: <div id="vue-container" data="..."> の searchResult.job_offers
- 発注者履歴: <div id="job-offers-container" data="..."> の contracts.contracts と
  <div id="employer-profile-container" data="..."> の発注者要約
- 案件詳細 (--details): 埋め込みJSONがないため、サーバー描画テキストから
  掲載日・応募期限・応募/契約/募集人数・本文を取り出す

使い方:
  python3 client.py                      # 募集中・新着順 1ページ目(50件)の要約
  python3 client.py --keyword 仕分け      # キーワード検索
  python3 client.py --pages 2 --json     # 2ページ分をJSONで出力
  python3 client.py --employer 7316193   # 発注者の募集実績(全ページ、20件/ページ)
  python3 client.py --employer 7316193 --details --json
      # 履歴に加え、各案件詳細(掲載日・人数・本文)も取得する
  python3 client.py --job 13682393 --json   # 案件詳細1件のみ

注意: サイト仕様変更で壊れる。取得頻度は低く保つこと(定期観測は1日1回程度)。
robots.txt(2026-12-29確認)で /public/jobs と /public/employers は禁止対象に
含まれていない(/api/ は禁止、/api/v3/public/ のみ許可。本クライアントは
ページHTMLのみ読む)。検索一覧ペイロードには応募人数とカテゴリ名が含まれない
(カテゴリIDのみ)。発注者履歴ペイロードにはカテゴリ名が含まれるが、
掲載日と応募/契約人数は含まれないため、必要なら --details で補う。
"""
import argparse
import html as html_mod
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://crowdworks.jp/public/jobs/search"
EMPLOYER_BASE = "https://crowdworks.jp/public/employers"
JOB_BASE = "https://crowdworks.jp/public/jobs"
UA = "Mozilla/5.0 (case-research prototype; personal use)"


def fetch_html(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def parse_container(text: str, container_id: str) -> dict:
    """id="..." data="...JSON..." の埋め込みJSONを取り出す。

    data属性の後に style 等の属性が続く場合があるため、属性値の終端を
    文字列検索で決めず、エスケープを戻してから raw_decode で読む。
    """
    m = re.search(rf'id="{re.escape(container_id)}" data="', text)
    if not m:
        raise RuntimeError(f"{container_id} payload not found")
    data, _ = json.JSONDecoder().raw_decode(html_mod.unescape(text[m.end():]))
    return data


def fetch_page(page: int, keyword: str | None) -> dict:
    params = {"hide_expired": "true", "order": "new", "page": str(page)}
    if keyword:
        params["search[keywords]"] = keyword
    url = BASE + "?" + urllib.parse.urlencode(params)
    return parse_container(fetch_html(url), "vue-container")["searchResult"]


def normalize(raw: dict) -> dict:
    jo, payment = raw["job_offer"], raw["payment"]
    kind = next(iter(payment), None)
    pay = payment.get(kind, {}) if kind else {}
    return {
        "id": jo["id"],
        "title": jo["title"],
        "url": f"{JOB_BASE}/{jo['id']}",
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


def normalize_employer(user: dict) -> dict:
    feedback = user.get("feedback") or {}
    finished = user.get("project_finished_data") or {}
    return {
        "id": user.get("id"),
        "display_name": user.get("display_name"),
        "url": f"{EMPLOYER_BASE}/{user.get('id')}",
        "identity_verified": user.get("identity_verified"),
        "employer_rule_check_succeeded": user.get(
            "is_employer_rule_check_succeeded"),
        "feedback_average_score": feedback.get("average_score"),
        "feedback_total_count": feedback.get("total_count"),
        "job_offer_achievement_count": user.get("job_offer_achievement_count"),
        "project_finished_rate": finished.get("rate"),
        "project_total_acceptance_count": finished.get(
            "total_acceptance_count"),
        "project_total_finished_count": finished.get("total_finished_count"),
        "created_at": user.get("created_at"),
        "prefecture_name": user.get("prefecture_name"),
        "last_accessed_at": user.get("last_accessed_at"),
    }


def normalize_history_item(raw: dict) -> dict:
    condition = raw.get("condition_text") or ""
    amount = re.search(r"([\d,]+)\s*円", condition)
    return {
        "id": raw["job_offer_id"],
        "title": raw.get("job_offer_title"),
        "url": f"{JOB_BASE}/{raw['job_offer_id']}",
        "category_id": raw.get("job_offer_category_id"),
        "category_name": raw.get("job_offer_category_name"),
        "payment_type": raw.get("payment_type"),
        "condition_text": condition or None,
        "budget": int(amount.group(1).replace(",", "")) if amount else None,
        "is_active": raw.get("is_active"),
        "contracted": raw.get("contracted"),
        "private": raw.get("private"),
        "period": raw.get("period") or None,
    }


def fetch_employer_page(employer_id: int, page: int) -> tuple[dict, list[dict]]:
    url = f"{EMPLOYER_BASE}/{employer_id}/job_offers?page={page}"
    text = fetch_html(url)
    profile = parse_container(text, "employer-profile-container")
    employer = normalize_employer(
        profile["employer_profile_json"]["employer_user"])
    history = parse_container(text, "job-offers-container")
    items = [normalize_history_item(r) for r in history["contracts"]["contracts"]]
    return employer, items


def strip_tags(text: str) -> str:
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", "\n", text)
    lines = [html_mod.unescape(line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def fetch_job_detail(job_id: int) -> dict:
    text = strip_tags(fetch_html(f"{JOB_BASE}/{job_id}"))

    def find(pattern: str):
        m = re.search(pattern, text)
        return m.group(1) if m else None

    def find_int(label: str):
        value = find(rf"{label}\s*\n?\s*([\d,]+)\s*人")
        return int(value.replace(",", "")) if value else None

    description = None
    m = re.search(r"仕事の詳細\n(.*?)\nクライアント情報", text, re.S)
    if m:
        description = m.group(1).strip()
    return {
        "released_on": find(r"掲載日\s*\n?\s*(\d{4}年\d{1,2}月\d{1,2}日)"),
        "expired_on": find(r"応募期限\s*\n?\s*(\d{4}年\d{1,2}月\d{1,2}日)"),
        "applicants": find_int("応募した人"),
        "contracted_count": find_int("契約した人"),
        "recruiting_count": find_int("募集人数"),
        "description": description,
    }


def run_search(args) -> int:
    items, total = [], None
    for page in range(1, (args.pages or 1) + 1):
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


def run_employer(args) -> int:
    employer, items = None, []
    page = 1
    while True:
        if page > 1:
            time.sleep(args.sleep)
        employer, page_items = fetch_employer_page(args.employer, page)
        items.extend(page_items)
        total = employer["job_offer_achievement_count"]
        if args.pages and page >= args.pages:
            break
        if not page_items or (total is not None and len(items) >= total):
            break
        page += 1

    if args.details:
        limit = args.details_limit or len(items)
        for it in items[:limit]:
            time.sleep(args.sleep)
            try:
                it["detail"] = fetch_job_detail(it["id"])
            except urllib.error.HTTPError as exc:
                it["detail"] = {"error": f"HTTP {exc.code}"}
                if exc.code in (403, 429):
                    # ブロック・レート制限の可能性があるため、残りは取得しない
                    break
            except Exception as exc:  # 1件の失敗で全体を落とさない
                it["detail"] = {"error": str(exc)}

    total = employer["job_offer_achievement_count"]
    if args.json:
        print(json.dumps(
            {"employer": employer, "total": total,
             "count": len(items), "items": items},
            ensure_ascii=False, indent=2))
    else:
        print(f"{employer['display_name']} (ID {employer['id']}) "
              f"募集実績 total={total}件 / 取得={len(items)}件")
        for it in items:
            budget = f"{it['budget']:,}円" if it["budget"] else "金額表示なし"
            state = "募集中" if it["is_active"] else "募集終了等"
            print(f"- [{it['category_name']}] {it['title'][:50]}"
                  f" | {it['payment_type']} {budget} | {state} | {it['url']}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--keyword", default=None)
    ap.add_argument("--pages", type=int, default=None,
                    help="取得ページ数(検索は既定1、発注者履歴は既定で全ページ)")
    ap.add_argument("--employer", type=int, default=None,
                    help="発注者ID。指定すると募集実績を取得する")
    ap.add_argument("--job", type=int, default=None,
                    help="案件ID。指定すると案件詳細1件を取得する")
    ap.add_argument("--details", action="store_true",
                    help="発注者履歴の各案件詳細も取得する")
    ap.add_argument("--details-limit", type=int, default=None,
                    help="詳細取得の上限件数(既定は全件)")
    ap.add_argument("--sleep", type=float, default=1.0,
                    help="発注者履歴・詳細取得時のリクエスト間隔(秒)")
    ap.add_argument("--json", action="store_true", help="JSONで出力")
    args = ap.parse_args()

    if args.job:
        detail = fetch_job_detail(args.job)
        print(json.dumps({"id": args.job, "url": f"{JOB_BASE}/{args.job}",
                          **detail}, ensure_ascii=False, indent=2))
        return 0
    if args.employer:
        return run_employer(args)
    return run_search(args)


if __name__ == "__main__":
    sys.exit(main())
