#!/usr/bin/env python3
"""ランサーズ仕事検索をAPI風に読む試作クライアント(未成立)。

2026-12-28時点、この環境からの直接取得は HTTP 405 で拒否される
(ブラウザ風ヘッダでも同様)。ボット対策とみられ、回避はしない。
閲覧はユーザーのChrome拡張経由でのみ成立しているため、
定期観測に組み込む場合はその経路が前提になる。

このファイルは、取得できる環境になった場合の入口として置く。
現状は実行すると 405 を報告して終了する。
"""
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://www.lancers.jp/work/search"
UA = "Mozilla/5.0 (case-research prototype; personal use)"


def main() -> int:
    url = BASE + "?" + urllib.parse.urlencode({"open": "1"})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print(f"取得成功: {r.status} {len(r.read())} bytes")
            print("パーサは未実装。HTML構造を確認してから実装すること。")
            return 0
    except urllib.error.HTTPError as e:
        print(f"取得不可: HTTP {e.code}。直接取得は拒否されている。"
              "Chrome拡張経由の閲覧が前提。")
        return 1


if __name__ == "__main__":
    sys.exit(main())
