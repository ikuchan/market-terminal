"""ウィジェット（Android の KWGT）向け：主要指数と最新の見出しを、そのまま貼れる短い文字にする。"""
from __future__ import annotations

import logging
from datetime import datetime

from .data import NoData
from .news import top
from .wei import wei

logger = logging.getLogger(__name__)

WIDGET_SYMBOLS = ("^GSPC", "^IXIC", "^N225", "JPY=X", "^TNX")  # 載せる指数（WEI の中から。仮・本人の確認待ち）
WIDGET_NEWS = 5  # 載せる見出しの数


def _index_line(r: dict) -> str:
    if r.get("error"):
        return f"{r['name']}  取得できず"
    return f"{r['name']}  {r['last']:,.2f}  {r['change_pct']:+.2f}%"


def widget() -> dict:
    rows = {r["symbol"]: r for r in wei()["rows"]}
    indices = "\n".join(_index_line(rows[s]) for s in WIDGET_SYMBOLS if s in rows)
    try:
        items = top()["items"][:WIDGET_NEWS]
        news = "\n".join(f"・{i.get('title_ja') or i['title']}" for i in items)
    except NoData:
        logger.warning("ウィジェットのニュースが取れない")
        news = "ニュースを取得できず"
    return {"indices": indices, "news": news, "updated": datetime.now().strftime("%m/%d %H:%M")}
