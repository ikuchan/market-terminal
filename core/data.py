"""株価データの取得とキャッシュ（OpenBB 経由で Yahoo Finance）。"""
from __future__ import annotations

import re
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "cache"
CACHE_TTL = 15 * 60  # 秒。Yahoo は15〜20分遅れなので、それより細かく取りに行かない

# 銘柄は画面の入力欄から来て、キャッシュのファイル名にもなるので厳しく絞る
SYMBOL_RE = re.compile(r"^\^?[A-Z0-9][A-Z0-9.\-=]{0,19}$")


class BadSymbol(ValueError):
    pass


class NoData(LookupError):
    pass


def normalize_symbol(symbol: str) -> str:
    s = symbol.strip().upper()
    if not SYMBOL_RE.match(s) or ".." in s:
        raise BadSymbol(f"銘柄の書き方が違います: {symbol!r}")
    return s


def daily(symbol: str, start: str = "2015-01-01") -> pd.DataFrame:
    """日足（open/high/low/close/volume、index は日付）。15分はキャッシュを使う。"""
    s = normalize_symbol(symbol)
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / f"daily_{s}.pkl"
    if path.exists() and time.time() - path.stat().st_mtime < CACHE_TTL:
        return pd.read_pickle(path)

    from openbb import obb  # 読み込みが重いので使うときに

    try:
        df = obb.equity.price.historical(s, provider="yfinance", start_date=start).to_df()
    except Exception as e:  # OpenBB は「データなし」も例外で返す
        raise NoData(f"{s} のデータが取れません") from e
    if df.empty:
        raise NoData(f"{s} のデータがありません")
    df.index = pd.to_datetime(df.index)
    df = df[["open", "high", "low", "close", "volume"]].dropna(subset=["open", "high", "low", "close"]).sort_index()
    if len(df) < 2:
        raise NoData(f"{s} のデータが足りません")
    df.to_pickle(path)
    return df
