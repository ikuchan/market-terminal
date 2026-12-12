"""ウィジェット（KWGT）向けの短い文字。外の通信はしない。"""
from fastapi.testclient import TestClient

from core import widget


def test_widget_lines(monkeypatch):
    rows = [
        {"region": "米国", "name": "S&P 500", "symbol": "^GSPC", "last": 6812.345, "change": 35.0, "change_pct": 0.5163, "as_of": "2026-12-11"},
        {"region": "米国", "name": "NYダウ", "symbol": "^DJI", "last": 1.0, "change": 0.0, "change_pct": 0.0, "as_of": "2026-12-11"},
        {"region": "日本", "name": "日経平均", "symbol": "^N225", "error": "取れない"},
        {"region": "為替", "name": "ドル円", "symbol": "JPY=X", "last": 151.234, "change": -0.5, "change_pct": -0.33, "as_of": "2026-12-12"},
    ]
    items = [{"title": f"T{i}", "title_ja": f"訳{i}", "url": "https://x", "time": "2026-12-12T00:00:00Z"} for i in range(8)]
    items[1].pop("title_ja")
    monkeypatch.setattr(widget, "wei", lambda: {"rows": rows})
    monkeypatch.setattr(widget, "top", lambda: {"items": items})
    monkeypatch.setattr(widget, "WIDGET_SYMBOLS", ("^GSPC", "^N225", "JPY=X"))
    d = widget.widget()
    assert d["indices"] == "S&P 500  6,812.35  +0.52%\n日経平均  取得できず\nドル円  151.23  -0.33%"  # NYダウは選んでいない
    assert d["news"].split("\n") == ["・訳0", "・T1", "・訳2", "・訳3", "・訳4"]  # 訳が無ければ原文
    assert d["updated"]


def test_widget_survives_news_failure(monkeypatch):
    from core.data import NoData

    def boom():
        raise NoData("取れない")

    monkeypatch.setattr(widget, "wei", lambda: {"rows": []})
    monkeypatch.setattr(widget, "top", boom)
    assert widget.widget()["news"] == "ニュースを取得できず"


def test_api_widget(monkeypatch):
    from api import main

    monkeypatch.setattr(main, "widget", lambda: {"indices": "x", "news": "y", "updated": "z"})
    r = TestClient(main.app).get("/api/widget")
    assert r.status_code == 200 and r.json() == {"indices": "x", "news": "y", "updated": "z"}
