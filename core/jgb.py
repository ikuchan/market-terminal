"""日本の 10 年国債の利回り。Yahoo に無いので、財務省が毎営業日に出す CSV（翌営業日に前日分）から読む。"""
from __future__ import annotations

import re
import urllib.request

from .data import NoData, cached

URL = "https://www.mof.go.jp/jgbs/reference/interest_rate/jgbcm.csv"  # 今月分
ALL_URL = "https://www.mof.go.jp/jgbs/reference/interest_rate/data/jgbcm_all.csv"  # 先月末まで
TEN_YEAR_COL = 10  # 基準日,1年,…,10年 の 10 年の列
ERAS = {"R": 2018, "H": 1988, "S": 1925}  # 和暦の頭文字と、元年の前の年


def _get(url: str) -> str:
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.read().decode("shift_jis", errors="replace")


def parse(text: str) -> list[tuple[str, float]]:
    """（日付、10 年の利回り）の並び。日付が和暦でない行（見出し、空行、注記）と、値が数でない行は読まない。"""
    out = []
    for line in text.splitlines():
        cells = line.split(",")
        m = re.fullmatch(r"([RHS])(\d+)\.(\d+)\.(\d+)", cells[0])
        if not m or len(cells) <= TEN_YEAR_COL:
            continue
        try:
            y = float(cells[TEN_YEAR_COL])
        except ValueError:
            continue
        era, year, month, day = m.groups()
        out.append((f"{ERAS[era] + int(year)}-{int(month):02d}-{int(day):02d}", y))
    return out


def jgb10() -> dict:
    """WEI の行と同じ形（last・change・change_pct・as_of）。月初めで今月分が 1 行しかなければ先月までの分を足す。"""

    def fetch() -> list[tuple[str, float]]:
        rows = parse(_get(URL))
        return rows if len(rows) >= 2 else parse(_get(ALL_URL))[-2:] + rows

    try:
        rows = cached("jgb10", fetch)
    except OSError as e:  # つながらない・時間切れ（urllib のエラーは OSError の仲間）
        raise NoData(f"財務省の国債金利が取れない: {e}") from e
    if len(rows) < 2:
        raise NoData("日本の10年国債の利回りが取れない")
    (_, prev), (as_of, last) = rows[-2], rows[-1]
    return {"last": last, "change": round(last - prev, 4), "change_pct": round((last / prev - 1) * 100, 2), "as_of": as_of}
