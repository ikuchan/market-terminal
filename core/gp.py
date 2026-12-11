"""GP：日足ローソク足＋50日・200日移動平均。"""
from __future__ import annotations

import math

from .data import daily, normalize_symbol


def _points(series):
    return [
        {"time": t.strftime("%Y-%m-%d"), "value": round(float(v), 4)}
        for t, v in series.items()
        if not math.isnan(v)
    ]


def gp(symbol: str) -> dict:
    df = daily(symbol)
    close = df["close"]
    candles = [
        {
            "time": t.strftime("%Y-%m-%d"),
            "open": round(float(r.open), 4),
            "high": round(float(r.high), 4),
            "low": round(float(r.low), 4),
            "close": round(float(r.close), 4),
        }
        for t, r in df.iterrows()
        if not any(math.isnan(x) for x in (r.open, r.high, r.low, r.close))
    ]
    last, prev = float(close.iloc[-1]), float(close.iloc[-2])

    return {
        "symbol": normalize_symbol(symbol),
        "last": round(last, 4),
        "change": round(last - prev, 4),
        "change_pct": round((last / prev - 1) * 100, 2),
        "as_of": df.index[-1].strftime("%Y-%m-%d"),
        "candles": candles,
        "ma50": _points(close.rolling(50).mean()),
        "ma200": _points(close.rolling(200).mean()),
    }
