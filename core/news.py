"""N：銘柄のニュースの見出し（新しい順）。銘柄なしの N は主要な銘柄の見出しをまとめたもの。"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .data import NoData, cached, normalize_symbol
from .translate import to_japanese

logger = logging.getLogger(__name__)

LIMIT = 30  # 見せる本数の上限
# 銘柄なしの N で見出しを集める銘柄（主要指数・ドル円・大型株。仮・本人の確認待ち）
TOP_SYMBOLS = ("^GSPC", "^IXIC", "^N225", "JPY=X", "NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "7203.T")
TOP_LIMIT = 40  # まとめたときの本数の上限（訳すのはこの本数まで）
WORKERS = 4  # Yahoo に同時に聞く数


def _fetch(s: str) -> pd.DataFrame:
    from openbb import obb

    try:
        return obb.news.company(s, provider="yfinance").to_df()
    except Exception as e:  # OpenBB は「記事なし」も例外で返す
        raise NoData(f"{s} のニュースが取れません") from e


def _items(s: str) -> list[dict]:
    """訳を付ける前の見出し（新しい順）。"""
    df = cached(f"news_{s}", lambda: _fetch(s))
    items = []
    for t, r in df.sort_index(ascending=False).iterrows():
        url = str(r.get("url") or "")
        if not url.startswith(("https://", "http://")):  # 外から来たリンク。javascript: などは画面に出さない
            continue
        ts = pd.Timestamp(t)
        ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
        items.append({"time": ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "title": str(r["title"]), "url": url,
                      "source": str(r.get("source") or "")})
    return items


def _with_japanese(items: list[dict]) -> list[dict]:
    ja = to_japanese([i["title"] for i in items])
    for i in items:
        if i["title"] in ja:
            i["title_ja"] = ja[i["title"]]
    return items


def news(symbol: str) -> dict:
    s = normalize_symbol(symbol)
    items = _items(s)
    if not items:
        raise NoData(f"{s} のニュースがありません")
    return {"symbol": s, "items": _with_japanese(items[:LIMIT])}


def _items_or_empty(s: str) -> list[dict]:
    try:
        return [{**i, "symbol": s} for i in _items(s)]
    except NoData:
        logger.warning("%s のニュースが取れないので、まとめから外す", s)
        return []


def top() -> dict:
    """主要な銘柄の見出しをまとめ、同じ記事は一つにして新しい順に。"""
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        groups = list(pool.map(_items_or_empty, TOP_SYMBOLS))
    seen, items = set(), []
    for i in sorted((i for g in groups for i in g), key=lambda i: i["time"], reverse=True):
        if i["url"] not in seen:
            seen.add(i["url"])
            items.append(i)
    if not items:
        raise NoData("主要な銘柄のニュースが取れません")
    return {"symbol": "主要", "items": _with_japanese(items[:TOP_LIMIT])}
