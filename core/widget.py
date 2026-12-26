"""ホーム画面のウィジェット向け：主要な数字と最新の見出しを、そのまま出せる短い文字にする。"""
from __future__ import annotations

import logging
import random
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pandas as pd

from .data import NoData, daily
from .localnews import local
from .news import top
from .wei import WORKERS

logger = logging.getLogger(__name__)

# （ウィジェットの名前、記号）。並べる順（2026-12-12 本人の指定。USDJPY は全角だと桁がずれるので 2026-12-26 に「ドル円」から変えた）。JGB10 は Yahoo に無いので財務省から（core/jgb.py）
WIDGET_ROWS = (("SP500", "^GSPC"), ("USGG10", "^TNX"), ("ANT", "ANT"), ("225", "^N225"),
               ("USDJPY", "JPY=X"), ("JPGG10", "JGB10"), ("SOLYEN", "SOL-JPY"))
YIELDS = {"^TNX", "JGB10"}  # 利回り。値は %、比べた値は bp（0.01%）の差で出す
# 比べる相手（見出し、どれだけ前の終値か）。None は一つ前の足（前日比）。その日が休みなら、その前の営業日の終値。
# 見出しは半角（スマホの等幅の字では、全角が半角 2 文字分にならず列がずれる）
PERIODS = (("1D", None), ("1M", pd.DateOffset(months=1)), ("3M", pd.DateOffset(months=3)), ("1Y", pd.DateOffset(years=1)))
WIDGET_NEWS = 30  # 載せる見出しの数（ウィジェットの中でスクロールする）
LOCAL_PICK = 3  # 地域のニュース（直近 7 日）からランダムに選んで、いちばん上に出す数。言葉ごとに少なくとも 1 本（2026-12-14 本人の希望）。選び直すのは中身を作り直すとき
NAME_WIDTH, VALUE_WIDTH, CHANGE_WIDTH = 6, 9, 7  # 等幅で桁をそろえる幅（全角は 2 と数える）
# スマホは 8 秒しか待てないのに、久しぶりに作ると取得と翻訳で 20 秒かかることがある。サーバーが裏で作っておく（2026-12-14 本人の承認）
PREPARE_EVERY = 10 * 60  # 秒。裏で作り直す間隔
STALE_AFTER = 30 * 60  # 秒。裏の作り直しが止まり、これより古ければ、その場で作る


def _width(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def _rjust(s: str, w: int) -> str:
    return " " * (w - _width(s)) + s


def _ref(close: pd.Series, offset) -> float | None:
    """比べる相手の終値。まだ無い期間（上場したばかりなど）は None。"""
    if offset is None:
        return float(close.iloc[-2]) if len(close) >= 2 else None
    before = close[close.index <= close.index[-1] - offset]
    return float(before.iloc[-1]) if len(before) else None


def _change(last: float, ref: float | None, yields: bool) -> str:
    if ref is None:
        return "--"
    if yields:
        bp = (last - ref) * 100
        return f"{bp:+.1f}bp" if abs(bp) < 10 else f"{bp:+.0f}bp"
    return f"{(last / ref - 1) * 100:+.1f}%"


# 前に取れた行と見出し（記号 → 行、"news" → (見出し, リンク)、"updated" → 数字が最後に取れた時刻）。ネットが一時的に切れても全部「取得できず」にしない
_last_good: dict = {}


def _now() -> str:
    return datetime.now().strftime("%m/%d %H:%M")


def _line(name: str, sym: str) -> tuple[str, bool]:
    """1 行と、いま取れたか。取れずに前の値を出す行は、名前のうしろの空きに * を付ける。"""
    head = name + " " * (NAME_WIDTH - _width(name)) + "  "
    try:
        close = daily(sym)["close"].dropna()
    except NoData:
        logger.warning("ウィジェットの %s が取れない。前に取れた値があれば出す", sym)
        old = _last_good.get(sym)
        return (head[:-1] + "*" + old[len(head):] if old else head + "取得できず"), False
    last = float(close.iloc[-1])
    yields = sym in YIELDS
    value = f"{last:.3f}%" if yields else f"{last:,.2f}"
    changes = "".join(_rjust(_change(last, _ref(close, off), yields), CHANGE_WIDTH) for _, off in PERIODS)
    _last_good[sym] = line = head + _rjust(value, VALUE_WIDTH) + changes
    return line, True


def _header() -> str:
    return " " * (NAME_WIDTH + 2) + _rjust("LAST", VALUE_WIDTH) + "".join(_rjust(h, CHANGE_WIDTH) for h, _ in PERIODS)


def _pick_local(pool: list[dict]) -> list[dict]:
    """言葉ごとにランダムに 1 本ずつ、足りない分は残りからランダムに。合わせて LOCAL_PICK 本まで。"""
    groups: dict[str, list[dict]] = {}
    for i in pool:
        groups.setdefault(i.get("q", ""), []).append(i)
    mine = [random.choice(g) for g in groups.values()][:LOCAL_PICK]
    rest = [i for i in pool if i not in mine]
    return mine + random.sample(rest, min(LOCAL_PICK - len(mine), len(rest)))


def widget() -> dict:
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        rows = list(ex.map(lambda r: _line(*r), WIDGET_ROWS))
    indices = "\n".join([_header(), *(line for line, _ in rows)])
    if any(fresh for _, fresh in rows):  # 一つも取れなければ、時刻は前のまま（古い数字を新しく見せない）
        _last_good["updated"] = _now()
    try:
        pool = local()
    except Exception:
        logger.exception("地域のニュースが取れないので、市場のニュースだけ出す")
        pool = []
    mine = _pick_local(pool)
    rest = [i for i in pool if i not in mine]
    try:
        # 選んだ地域の見出しをいちばん上に。その下は市場と残りの地域の見出しを新しい順に（新しければ地域のものも入る）
        below = sorted(top()["items"] + rest, key=lambda i: i["time"], reverse=True)
        items = mine + below[: WIDGET_NEWS - len(mine)]
        news = "\n".join("・" + " ".join((i.get("title_ja") or i["title"]).split()) for i in items)  # 改行が混じると links とずれる
        links = [i["url"] for i in items]  # 見出しと同じ順。押したら記事を開く（アプリ 0.7 から）
        _last_good["news"] = (news, links)
    except NoData:
        logger.warning("ウィジェットのニュースが取れない。前に取れた見出しがあれば出す")
        news, links = _last_good.get("news", ("ニュースを取得できず", []))
    return {"indices": indices, "news": news, "links": links, "updated": _last_good.get("updated") or _now()}


_prepared: tuple[float, dict] | None = None  # （作った時刻、中身）
_prepare_lock = threading.Lock()


def prepare() -> None:
    """中身を作って覚えておく。失敗しても前のものを残し、例外は出さない（裏の繰り返しを止めない）。"""
    global _prepared
    with _prepare_lock:  # 裏とその場で同時に作らない
        t0 = time.monotonic()
        try:
            d = widget()
        except Exception:
            logger.exception("ウィジェットの中身を作れない。前のものを残す")
            return
        _prepared = (time.monotonic(), d)
        logger.info("ウィジェットの中身を作った（%.1f 秒）", time.monotonic() - t0)


def latest() -> dict:
    """覚えている中身。まだ無いか、古すぎればその場で作る。"""
    p = _prepared
    if p is None or time.monotonic() - p[0] > STALE_AFTER:
        prepare()
        p = _prepared
    if p is None:
        raise NoData("ウィジェットの中身を作れません")
    return p[1]


def keep_prepared() -> None:
    """裏のスレッドで回す：PREPARE_EVERY ごとに作り直す。"""
    while True:
        prepare()
        time.sleep(PREPARE_EVERY)
