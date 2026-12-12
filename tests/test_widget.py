"""ウィジェット（KWGT）向けの短い文字。外の通信はしない。"""
from fastapi.testclient import TestClient

from core import widget


def test_widget_lines(monkeypatch):
    rows = {
        "^GSPC": {"last": 6812.345, "change": 35.0, "change_pct": 0.5163},
        "^N225": {"error": "取れない"},
        "JPY=X": {"last": 151.234, "change": -0.5, "change_pct": -0.33},
        "^TNX": {"last": 4.883, "change": -0.046, "change_pct": -0.93},
        "SOL-JPY": {"last": 9365.8, "change": 14.5, "change_pct": 0.155},
    }
    items = [{"title": f"T{i}", "title_ja": f"訳{i}", "url": "https://x", "time": "2026-12-12T00:00:00Z"} for i in range(30)]
    items[1].pop("title_ja")
    monkeypatch.setattr(widget, "_row", lambda region, name, sym: rows[sym])
    monkeypatch.setattr(widget, "jgb10", lambda: {"last": 2.681, "change": 0.031, "change_pct": 1.17})
    monkeypatch.setattr(widget, "top", lambda: {"items": items})
    d = widget.widget()
    assert d["indices"].split("\n") == [
        "SP500     6,812.35  +0.52%",
        "日経225  取得できず",
        "ドル円      151.23  -0.33%",
        "USGG10      4.883%  -4.6bp",  # 利回りは % と bp（0.01%）で
        "JPGG10      2.681%  +3.1bp",
        "SOL円     9,365.80  +0.15%",
    ]
    news = d["news"].split("\n")
    assert len(news) == widget.WIDGET_NEWS and news[:3] == ["・訳0", "・T1", "・訳2"]  # 訳が無ければ原文
    assert d["updated"]


def test_widget_jgb_failure(monkeypatch):
    from core.data import NoData

    def boom():
        raise NoData("取れない")

    monkeypatch.setattr(widget, "_row", lambda region, name, sym: {"last": 1.0, "change": 0.0, "change_pct": 0.0})
    monkeypatch.setattr(widget, "jgb10", boom)
    monkeypatch.setattr(widget, "top", lambda: {"items": []})
    assert "JPGG10   取得できず" in widget.widget()["indices"]


def test_widget_survives_news_failure(monkeypatch):
    from core.data import NoData

    def boom():
        raise NoData("取れない")

    monkeypatch.setattr(widget, "_row", lambda region, name, sym: {"error": "x"})
    monkeypatch.setattr(widget, "jgb10", lambda: {"error": "x"})
    monkeypatch.setattr(widget, "top", boom)
    assert widget.widget()["news"] == "ニュースを取得できず"


def test_api_widget(monkeypatch):
    from api import main

    monkeypatch.setattr(main, "widget", lambda: {"indices": "x", "news": "y", "updated": "z"})
    r = TestClient(main.app).get("/api/widget")
    assert r.status_code == 200 and r.json() == {"indices": "x", "news": "y", "updated": "z"}
