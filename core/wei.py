"""WEI：世界の主要指数（直近2本の日足の終値で前日比）。"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from .data import NoData, daily

# （地域、画面の名前、Yahoo の記号）。並べる順に書く
INDICES = [
    ("米国", "S&P 500", "^GSPC"),
    ("米国", "NASDAQ", "^IXIC"),
    ("米国", "NYダウ", "^DJI"),
    ("日本", "日経平均", "^N225"),
    ("日本", "TOPIX（ETF 1306）", "1306.T"),  # Yahoo に TOPIX 指数（^TOPX）が無いので連動 ETF で代える
    ("欧州", "DAX", "^GDAXI"),
    ("欧州", "FTSE 100", "^FTSE"),
    ("アジア", "ハンセン", "^HSI"),
    ("アジア", "上海総合", "000001.SS"),
    ("為替", "ドル円", "JPY=X"),
    ("金利", "米10年債利回り", "^TNX"),
]
WORKERS = 4  # 同時に取りに行く数の上限（Yahoo に弾かれないように）


def _row(region: str, name: str, sym: str) -> dict:
    row = {"region": region, "name": name, "symbol": sym}
    try:
        df = daily(sym)
    except NoData as e:
        return row | {"error": str(e)}
    last, prev = float(df["close"].iloc[-1]), float(df["close"].iloc[-2])
    return row | {
        "last": round(last, 4),
        "change": round(last - prev, 4),
        "change_pct": round((last / prev - 1) * 100, 2),
        "as_of": df.index[-1].strftime("%Y-%m-%d"),
    }


def wei() -> dict:
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        rows = list(ex.map(lambda r: _row(*r), INDICES))
    return {"rows": rows}
