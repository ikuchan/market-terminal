"""地域のニュース：Google ニュースの検索結果（RSS）から、決めた言葉の日本語の見出しを取る。

調べる言葉は config.local.json（git の外）の "local_news" に置く。住んでいる場所などが推せるので公開リポジトリに載せない。
見出しにその言葉が入っている記事だけ出す。ファイルが無ければ何も出さない。日本語の記事を日本語で探すので、翻訳はしない。
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from .data import ROOT, cached

logger = logging.getLogger(__name__)

QUERIES_FILE = ROOT / "config.local.json"
URL = "https://news.google.com/rss/search?q={q}+when:7d&hl=ja&gl=JP&ceid=JP:ja"  # 直近 7 日
PER_QUERY = 4  # 言葉ごとに出す本数（新しいものから）
TIMEOUT = 10  # 秒
# 見出しではない、宣伝やお知らせのページを出すところ（仮）
EXCLUDE_SOURCES = {"tenki.jp", "中古車のガリバー", "選挙ドットコム"}


def queries() -> list[str]:
    if not QUERIES_FILE.exists():
        return []
    try:
        words = json.loads(QUERIES_FILE.read_text(encoding="utf-8")).get("local_news", [])
    except (OSError, ValueError, AttributeError):
        logger.warning("config.local.json が読めないので、地域のニュースは出さない", exc_info=True)
        return []
    return [w for w in words if isinstance(w, str) and w.strip()]


def _get(q: str) -> str:
    req = urllib.request.Request(URL.format(q=urllib.parse.quote(q)), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read().decode("utf-8")


def parse(text: str) -> list[dict]:
    """RSS から見出し（新しい順）。壊れていれば空。"""
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []
    items = []
    for it in root.iter("item"):
        title, url, source = it.findtext("title") or "", it.findtext("link") or "", it.findtext("source") or ""
        if source in EXCLUDE_SOURCES or not url.startswith(("https://", "http://")):
            continue
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3]
        try:
            ts = parsedate_to_datetime(it.findtext("pubDate") or "")
        except (TypeError, ValueError):
            continue
        items.append({"time": ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "title": title, "url": url, "source": source})
    return sorted(items, key=lambda i: i["time"], reverse=True)


def local() -> list[dict]:
    """言葉ごとに新しい PER_QUERY 本。取れなかった言葉は飛ばす。同じ記事は一つにする。"""
    seen, out = set(), []
    for q in queries():
        key = hashlib.sha1(q.encode()).hexdigest()[:10]  # 言葉そのものはファイル名にもログにも出さない
        t0 = time.monotonic()
        try:
            items = cached(f"localnews_{key}", lambda q=q: parse(_get(q)))
        except OSError:
            logger.warning("地域のニュースが取れない（%s）", key, exc_info=True)
            continue
        logger.debug("地域のニュース %s：%d 本（%.1f 秒）", key, len(items), time.monotonic() - t0)
        # Google は本文にしか出てこない記事も返し、それは関係の薄いものが多いので、見出しにその言葉があるものだけ
        for i in [i for i in items if q in i["title"]][:PER_QUERY]:
            if i["url"] not in seen:
                seen.add(i["url"])
                out.append(i)
    return out
