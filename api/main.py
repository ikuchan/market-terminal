"""FastAPI：コマンドを解釈して core に振り分け、web/ を配る。

起動（待ち受けは 127.0.0.1 だけ）:
    .venv/bin/uvicorn api.main:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from core.ask import ask
from core.bt import BadRule, backtest
from core.data import BadSymbol, NoData
from core.gp import gp
from core.localnews import local_news, matching
from core.news import news, top
from core.search import VERBS, search
from core.wei import wei
from core.widget import keep_prepared, latest

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s:%(lineno)d - %(message)s")

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
APP_DIR = ROOT / "data/app"  # スマホのアプリの新しい版の置き場。scripts/publish_app.sh が入れる（git に載せない）
load_dotenv(ROOT / ".env")  # 秘密（ANTHROPIC_API_KEY・FRED_API_KEY）。無ければ何もしない

HELP = "使えるコマンド: <銘柄> GP（チャート）、<銘柄> N（ニュース。銘柄を省くと主要な銘柄のまとめ）、<銘柄> BT [SMA 短 長]（バックテスト）、WEI（世界の主要指数）。ほかの文字は名前で検索（例 トヨタ、ソラナ、米国債、日本国債 10年）"


@asynccontextmanager
async def lifespan(app: FastAPI):
    from openbb import obb  # noqa: F401  読み込みが重いので起動時に済ませる

    from core.bt import warm_up

    threading.Thread(target=warm_up, name="bt-warm-up", daemon=True).start()  # 待ち受けは止めずに裏で
    threading.Thread(target=keep_prepared, name="widget-prepare", daemon=True).start()  # スマホを待たせない
    yield


app = FastAPI(title="market-terminal", lifespan=lifespan, docs_url=None, redoc_url=None)


def _error(status: int, msg: str) -> JSONResponse:
    return JSONResponse({"error": msg}, status_code=status)


@app.get("/api/cmd")
def cmd(q: str = Query(..., max_length=100)):
    """例: q="NVDA GP"。同期関数なので取得中も他の要求は止まらない（スレッドで動く）。"""
    parts = q.split()
    verb = parts[1].upper() if len(parts) >= 2 else (parts[0].upper() if parts else "")
    try:
        if parts and len(parts) == 1 and verb == "WEI":
            return {"type": "wei", "data": wei()}
        if len(parts) == 2 and verb == "GP":
            return {"type": "gp", "data": gp(parts[0])}
        if len(parts) == 1 and verb == "N":
            return {"type": "n", "data": top()}
        if len(parts) == 2 and verb == "N":
            return {"type": "n", "data": news(parts[0])}
        if len(parts) >= 2 and verb == "BT":
            return {"type": "bt", "data": backtest(parts[0], parts[2:])}
    except (BadSymbol, BadRule) as e:
        return _error(400, str(e))
    except NoData as e:
        return _error(404, str(e))
    if words := matching(q, whole=True):  # 地域のニュースの言葉（config.local.json）なら、そのニュース
        try:
            return {"type": "n", "data": local_news(words[0])}
        except NoData as e:
            return _error(404, str(e))
    found = search(q)  # コマンドに当たらなければ、名前や記号で探す
    if found["results"]:
        return {"type": "search", "data": found}
    if _askable(q):  # 一覧にも無ければ Haiku に聞く
        try:
            return {"type": "search", "data": ask(q)}
        except NoData as e:
            return _error(404, str(e))
    return _error(400, f"知らないコマンドで、名前でも見つかりません: {q.strip()!r}。{HELP}")


SUGGEST_LIMIT = 8  # ドロップダウンに出す候補の数


def _askable(q: str) -> bool:
    """Haiku に聞く意味がある言葉か。空や、コマンドの語（GP・N・BT・WEI）を含むもの（打ち間違えたコマンド）は聞かない。"""
    words = q.upper().split()
    return bool(words) and not VERBS & set(words)


@app.get("/api/suggest")
def suggest(q: str = Query("", max_length=100)):
    """打っている途中の候補（一覧だけ。外には聞かない）。一覧に無ければ ask=True（Enter で Haiku に聞ける）。"""
    mine = [{"kind": "地域のニュース", "name": w, "symbol": "", "cmd": w} for w in matching(q)]
    results = (mine + search(q)["results"])[:SUGGEST_LIMIT]
    return {"results": results, "ask": not results and _askable(q)}


@app.get("/api/widget")
def widget_text():
    """Android のウィジェット（KWGT）用。指数と見出しを、そのまま貼れる文字で返す。"""
    try:
        return latest()
    except NoData as e:
        return _error(404, str(e))


@app.get("/app/{name}")
def app_release(name: str):
    """アプリの自動更新（android の Updater）が取りに来る、版の知らせと APK。"""
    path = APP_DIR / name
    if name not in ("version.txt", "mkt.apk") or not path.is_file():
        return _error(404, "ありません")
    return FileResponse(path, headers={"Cache-Control": "no-store"})


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
