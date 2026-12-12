"""ホーム画面のウィジェット向け：主要な数字と最新の見出しを、そのまま出せる短い文字にする。"""
from __future__ import annotations

import logging
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from .data import NoData
from .jgb import jgb10
from .news import top
from .wei import WORKERS, _row

logger = logging.getLogger(__name__)

# （ウィジェットの名前、Yahoo の記号）。並べる順。JGB10 は Yahoo に無いので財務省から（core/jgb.py）
WIDGET_ROWS = (("SP500", "^GSPC"), ("日経225", "^N225"), ("ドル円", "JPY=X"),
               ("USGG10", "^TNX"), ("JPGG10", "JGB10"), ("SOL円", "SOL-JPY"))
YIELDS = {"^TNX", "JGB10"}  # 利回り。% と bp（0.01%）で出す
WIDGET_NEWS = 30  # 載せる見出しの数（ウィジェットの中でスクロールする）
NAME_WIDTH, VALUE_WIDTH = 7, 9  # 等幅で数字の桁をそろえる幅（全角は 2 と数える）


def _width(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def _fetch(sym: str) -> dict:
    try:
        return jgb10() if sym == "JGB10" else _row("", "", sym)
    except NoData as e:
        return {"error": str(e)}


def _line(name: str, sym: str, r: dict) -> str:
    head = name + " " * (NAME_WIDTH - _width(name)) + "  "
    if r.get("error"):
        return head + "取得できず"
    if sym in YIELDS:
        return head + f"{r['last']:.3f}%".rjust(VALUE_WIDTH) + f"  {r['change'] * 100:+.1f}bp"
    return head + f"{r['last']:,.2f}".rjust(VALUE_WIDTH) + f"  {r['change_pct']:+.2f}%"


def widget() -> dict:
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        rows = list(ex.map(_fetch, [s for _, s in WIDGET_ROWS]))
    indices = "\n".join(_line(n, s, r) for (n, s), r in zip(WIDGET_ROWS, rows, strict=True))
    try:
        items = top()["items"][:WIDGET_NEWS]
        news = "\n".join(f"・{i.get('title_ja') or i['title']}" for i in items)
    except NoData:
        logger.warning("ウィジェットのニュースが取れない")
        news = "ニュースを取得できず"
    return {"indices": indices, "news": news, "updated": datetime.now().strftime("%m/%d %H:%M")}
