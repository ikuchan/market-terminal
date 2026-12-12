"""株価データの取得とキャッシュ（OpenBB 経由で Yahoo Finance）。"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "cache"
CACHE_TTL = 15 * 60  # 秒。Yahoo は15〜20分遅れなので、それより細かく取りに行かない

# 銘柄は画面の入力欄から来て、キャッシュのファイル名にもなるので厳しく絞る
SYMBOL_RE = re.compile(r"^\^?[A-Z0-9][A-Z0-9.\-=]{0,19}$")


logger = logging.getLogger(__name__)


class BadSymbol(ValueError):
    pass


class NoData(LookupError):
    pass


def normalize_symbol(symbol: str) -> str:
    s = symbol.strip().upper()
    if not SYMBOL_RE.match(s) or ".." in s:
        raise BadSymbol(f"銘柄の書き方が違います: {symbol!r}")
    return s


def cached[T](name: str, fetch: Callable[[], T]) -> T:
    """cache/<name>.pkl が CACHE_TTL 以内ならそれを、古ければ fetch() を呼んで書き直す。"""
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / f"{name}.pkl"
    if path.exists() and time.time() - path.stat().st_mtime < CACHE_TTL:
        try:
            return pd.read_pickle(path)
        except Exception:
            logger.warning("キャッシュ %s が読めないので取り直す", name, exc_info=True)
    t0 = time.monotonic()
    value = fetch()
    logger.info("取得 %s（%.1f 秒）", name, time.monotonic() - t0)
    tmp = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
    pd.to_pickle(value, tmp)
    tmp.replace(path)  # 書きかけを別の要求に読ませない
    return value


def daily(symbol: str, start: str = "2015-01-01", adjusted: bool = False) -> pd.DataFrame:
    """日足（open/high/low/close/volume、index は日付）。15分はキャッシュを使う。

    adjusted=False は株式分割だけを調整した値（画面に出す値）。True は配当も調整した値（バックテスト用。
    配当で値が下がる日を、持ち続けたときの損に数えないため）。
    """
    s = normalize_symbol(symbol)
    if m := re.fullmatch(r"JGB(\d{1,2})", s):  # 日本国債（年限）。Yahoo に無いので財務省から
        from .jgb import daily_jgb

        return daily_jgb(int(m[1]), start)
    adjustment = "splits_and_dividends" if adjusted else "splits_only"

    def fetch() -> pd.DataFrame:
        from openbb import obb  # 読み込みが重いので使うときに

        try:
            df = obb.equity.price.historical(s, provider="yfinance", start_date=start, adjustment=adjustment).to_df()
        except Exception as e:  # OpenBB は「データなし」も例外で返す
            raise NoData(f"{s} のデータが取れません") from e
        if df.empty:
            raise NoData(f"{s} のデータがありません")
        df.index = pd.to_datetime(df.index)
        df = df[["open", "high", "low", "close", "volume"]].dropna(subset=["open", "high", "low", "close"]).sort_index()
        if len(df) < 2:
            raise NoData(f"{s} のデータが足りません")
        return df

    return cached(f"daily_{'adj_' if adjusted else ''}{s}_{start}", fetch)
