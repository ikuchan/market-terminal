"""FastAPI：コマンドを解釈して core に振り分け、web/ を配る。

起動（待ち受けは 127.0.0.1 だけ）:
    .venv/bin/uvicorn api.main:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from core.data import BadSymbol, NoData
from core.gp import gp

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

HELP = "使えるコマンド: <銘柄> GP（例 NVDA GP、7203.T GP）"


@asynccontextmanager
async def lifespan(app: FastAPI):
    from openbb import obb  # noqa: F401  読み込みが重いので起動時に済ませる

    yield


app = FastAPI(title="market-terminal", lifespan=lifespan, docs_url=None, redoc_url=None)


def _error(status: int, msg: str) -> JSONResponse:
    return JSONResponse({"error": msg}, status_code=status)


@app.get("/api/cmd")
def cmd(q: str = Query(..., max_length=100)):
    """例: q="NVDA GP"。同期関数なので取得中も他の要求は止まらない（スレッドで動く）。"""
    parts = q.split()
    if len(parts) == 2 and parts[1].upper() == "GP":
        try:
            return {"type": "gp", "data": gp(parts[0])}
        except BadSymbol as e:
            return _error(400, str(e))
        except NoData as e:
            return _error(404, str(e))
    return _error(400, f"知らないコマンドです: {q.strip()!r}。{HELP}")


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
