"""日本国債の利回り。Yahoo に無いので、財務省が毎営業日に出す CSV（翌営業日に前日分）から読む。"""
from __future__ import annotations

import io
import re
import urllib.request

import pandas as pd

from .data import NoData, cached

URL = "https://www.mof.go.jp/jgbs/reference/interest_rate/jgbcm.csv"  # 今月分
ALL_URL = "https://www.mof.go.jp/jgbs/reference/interest_rate/data/jgbcm_all.csv"  # 1974 年から先月末まで（約 1MB）
ERAS = {"R": 2018, "H": 1988, "S": 1925}  # 和暦の頭文字と、元年の前の年


def _get(url: str) -> str:
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.read().decode("shift_jis", errors="replace")


def _date(s: str) -> pd.Timestamp | None:
    m = re.fullmatch(r"([RHS])(\d+)\.(\d+)\.(\d+)", s.strip())
    if not m:
        return None
    era, y, mo, d = m.groups()
    return pd.Timestamp(ERAS[era] + int(y), int(mo), int(d))


def parse(text: str) -> pd.DataFrame:
    """行は日付、列は年限（年、int）、値は利回り（%）。「-」は欠け。日付が和暦でない行（見出し・空行・注記）は読まない。"""
    lines = text.splitlines()
    head = next((i for i, line in enumerate(lines) if line.startswith("基準日")), None)
    if head is None:  # CSV でない（メンテナンスの画面など）か、形が変わった
        raise NoData("財務省の国債金利の表が読めない（見出しの行が無い）")
    df = pd.read_csv(io.StringIO("\n".join(lines[head:])), dtype=str)
    df.index = [_date(s) for s in df.pop("基準日").fillna("")]
    df = df[df.index.notna()]
    try:
        df.columns = [int(c.removesuffix("年")) for c in df.columns]
    except ValueError as e:
        raise NoData(f"財務省の国債金利の表の列が読めない: {list(df.columns)}") from e
    return df.apply(pd.to_numeric, errors="coerce").sort_index()


def curve() -> pd.DataFrame:
    """1974 年から今日までの全年限。先月末までの分と今月分をつなぐ。"""

    def fetch() -> pd.DataFrame:
        df = pd.concat([parse(_get(ALL_URL)), parse(_get(URL))])
        return df[~df.index.duplicated(keep="last")].sort_index()

    try:
        return cached("jgb_curve", fetch)
    except OSError as e:  # つながらない・時間切れ（urllib のエラーは OSError の仲間）
        raise NoData(f"財務省の国債金利が取れない: {e}") from e


def daily_jgb(tenor: int, start: str) -> pd.DataFrame:
    """data.daily と同じ形の日足。値は一日一つなので、始値・高値・安値・終値を同じにする。"""
    df = curve()
    if tenor not in df.columns:
        raise NoData(f"日本国債 {tenor} 年は財務省の表にありません")
    y = df[tenor].dropna()
    y = y[y.index >= pd.Timestamp(start)]
    if len(y) < 2:
        raise NoData(f"日本国債 {tenor} 年のデータが足りません")
    return pd.DataFrame({"open": y, "high": y, "low": y, "close": y, "volume": 0.0})


def jgb10() -> dict:
    """WEI の行と同じ形（last・change・change_pct・as_of）。"""
    y = curve()[10].dropna()
    if len(y) < 2:
        raise NoData("日本の10年国債の利回りが取れない")
    prev, last = float(y.iloc[-2]), float(y.iloc[-1])
    return {"last": last, "change": round(last - prev, 4), "change_pct": round((last / prev - 1) * 100, 2),
            "as_of": y.index[-1].strftime("%Y-%m-%d")}
