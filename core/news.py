"""N：銘柄のニュースの見出し（新しい順）。"""
from __future__ import annotations

import pandas as pd

from .data import NoData, cached, normalize_symbol
from .translate import to_japanese

LIMIT = 30  # 見せる本数の上限


def _fetch(s: str) -> pd.DataFrame:
    from openbb import obb

    try:
        return obb.news.company(s, provider="yfinance").to_df()
    except Exception as e:  # OpenBB は「記事なし」も例外で返す
        raise NoData(f"{s} のニュースが取れません") from e


def news(symbol: str) -> dict:
    s = normalize_symbol(symbol)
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
    if not items:
        raise NoData(f"{s} のニュースがありません")
    items = items[:LIMIT]
    ja = to_japanese([i["title"] for i in items])
    for i in items:
        if i["title"] in ja:
            i["title_ja"] = ja[i["title"]]
    return {"symbol": s, "items": items}
