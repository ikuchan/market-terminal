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

from .data import ROOT, NoData, cached
from .search import _fold

logger = logging.getLogger(__name__)

QUERIES_FILE = ROOT / "config.local.json"
URL = "https://news.google.com/rss/search?q={q}+when:7d&hl=ja&gl=JP&ceid=JP:ja"  # 直近 7 日
LIMIT = 30  # 検索窓から一つの言葉で出す本数
TIMEOUT = 10  # 秒
# 見出しではない、宣伝やお知らせのページを出すところ（仮）
EXCLUDE_SOURCES = {"tenki.jp", "中古車のガリバー", "選挙ドットコム", "Yahoo!ファイナンス", "Howl.Link"}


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


def _about(q: str) -> list[dict]:
    """その言葉の見出し（新しい順）。Google は本文にしか出てこない記事も返し、それは関係の薄いものが多いので、
    見出しにその言葉があるものだけ。取れなければ OSError。"""
    key = hashlib.sha1(q.encode()).hexdigest()[:10]  # 言葉そのものはファイル名にもログにも出さない
    t0 = time.monotonic()
    items = cached(f"localnews_{key}", lambda: parse(_get(q)))
    logger.debug("地域のニュース %s：%d 本（%.1f 秒）", key, len(items), time.monotonic() - t0)
    return [i for i in items if q in i["title"]]


def local() -> list[dict]:
    """全部の言葉の見出し（ウィジェットはここからランダムに選ぶ）。取れなかった言葉は飛ばす。同じ記事は一つにする。"""
    seen, out = set(), []
    for q in queries():
        try:
            items = _about(q)
        except OSError:
            logger.warning("地域のニュースが取れない", exc_info=True)
            continue
        for i in items:
            if i["url"] not in seen:
                seen.add(i["url"])
                out.append(i | {"q": q})  # どの言葉の見出しか（ウィジェットが言葉ごとに選ぶ）
    return out


def local_news(q: str) -> dict:
    """検索窓から：その言葉のニュースの一覧（N と同じ形）。"""
    try:
        items = _about(q)[:LIMIT]
    except OSError as e:
        raise NoData(f"{q} のニュースが取れません") from e
    if not items:
        raise NoData(f"{q} のニュースがありません（直近 7 日）")
    return {"symbol": q, "items": items}


def matching(q: str, whole: bool = False) -> list[str]:
    """打った文字に当たる地域の言葉（ひらがな・「〜市」まで含めた入力でも）。whole=False なら打っている途中でも。"""
    f = _fold(q.strip())
    if not f:
        return []
    return [w for w in queries() if _fold(w) in f or (not whole and f in _fold(w))]
