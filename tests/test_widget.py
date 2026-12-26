"""ウィジェット（KWGT）向けの短い文字。外の通信はしない。"""
from fastapi.testclient import TestClient

from core import widget
from core.data import NoData


def _closes(pairs):
    import pandas as pd

    return pd.DataFrame({"close": [v for _, v in pairs]}, index=pd.to_datetime([d for d, _ in pairs]))


FULL = [("2025-12-10", 50.0), ("2026-09-11", 80.0), ("2026-11-10", 90.0), ("2026-12-10", 99.0), ("2026-12-11", 100.0)]


def test_widget_lines(monkeypatch):
    frames = {
        "^GSPC": _closes(FULL),
        "^TNX": _closes([(d, v / 20) for d, v in FULL]),  # 利回り 2.5 → 5.0
        "ANT": _closes([("2026-11-20", 90.0), ("2026-12-10", 99.0), ("2026-12-11", 100.0)]),  # 上場して 1 か月たっていない
        "JPY=X": _closes(FULL),
        "JGB10": _closes([(d, v / 40) for d, v in FULL]),
        "SOL-JPY": _closes(FULL),
    }

    def fake_daily(sym):
        if sym == "^N225":
            raise NoData("取れない")
        return frames[sym]

    items = [{"title": f"T{i}", "title_ja": f"訳{i}", "url": "https://x", "time": "2026-12-12T00:00:00Z"} for i in range(30)]
    items[1].pop("title_ja")
    monkeypatch.setattr(widget, "daily", fake_daily)
    monkeypatch.setattr(widget, "top", lambda: {"items": items})
    d = widget.widget()
    # 名前 6 桁＋空き 2、値 9 桁、比べた値は 7 桁ずつ（全角は 2 桁と数える）
    pct = "  +1.0%" + " +11.1%" + " +25.0%" + "+100.0%"  # 前日・1か月前・3か月前・1年前の終値（休みなら前の営業日）と比べる
    assert d["indices"].split("\n") == [
        " " * 8 + "     LAST" + "     1D" + "     1M" + "     3M" + "     1Y",
        "SP500   " + "   100.00" + pct,
        "USGG10  " + "   5.000%" + " +5.0bp" + "  +50bp" + " +100bp" + " +250bp",  # 利回りは bp（0.01%）の差
        "ANT     " + "   100.00" + "  +1.0%" + "     --" * 3,  # まだ無い期間は --
        "225     取得できず",
        "USDJPY  " + "   100.00" + pct,
        "JPGG10  " + "   2.500%" + " +2.5bp" + "  +25bp" + "  +50bp" + " +125bp",
        "SOLYEN  " + "   100.00" + pct,
    ]
    news = d["news"].split("\n")
    assert len(news) == widget.WIDGET_NEWS and news[:3] == ["・訳0", "・T1", "・訳2"]  # 訳が無ければ原文
    assert d["updated"]

def test_widget_survives_news_failure(monkeypatch):
    from core.data import NoData

    def boom():
        raise NoData("取れない")

    monkeypatch.setattr(widget, "daily", lambda sym: boom())
    monkeypatch.setattr(widget, "top", boom)
    assert widget.widget()["news"] == "ニュースを取得できず"


def test_latest_reuses_the_prepared_widget(monkeypatch):
    calls = []
    monkeypatch.setattr(widget, "widget", lambda: calls.append(1) or {"n": len(calls)})
    monkeypatch.setattr(widget, "_prepared", None)
    clock = [1000.0]
    monkeypatch.setattr(widget.time, "monotonic", lambda: clock[0])
    assert widget.latest() == {"n": 1}  # まだ無ければその場で作る
    clock[0] += widget.PREPARE_EVERY
    assert widget.latest() == {"n": 1}  # 裏で作ったものがあれば、すぐ返す（作り直さない）
    clock[0] += widget.STALE_AFTER
    assert widget.latest() == {"n": 2}  # 裏の作り直しが止まって古すぎるときだけ、その場で作る


def test_prepare_keeps_the_old_one_on_failure(monkeypatch):
    monkeypatch.setattr(widget, "_prepared", None)
    monkeypatch.setattr(widget, "widget", lambda: {"n": 1})
    widget.prepare()

    def boom():
        raise RuntimeError("x")

    monkeypatch.setattr(widget, "widget", boom)
    widget.prepare()  # 例外を外に出さない（裏の繰り返しを止めない）
    assert widget.latest() == {"n": 1}


def test_api_widget(monkeypatch):
    from api import main

    monkeypatch.setattr(main, "latest", lambda: {"indices": "x", "news": "y", "updated": "z"})
    r = TestClient(main.app).get("/api/widget")
    assert r.status_code == 200 and r.json() == {"indices": "x", "news": "y", "updated": "z"}


def test_widget_keeps_last_good_values_on_failure(monkeypatch):
    """ネットが一時的に切れても、前に取れた値と見出しを出し続ける（全部「取得できず」にしない）。"""
    monkeypatch.setattr(widget, "daily", lambda sym: _closes(FULL))
    monkeypatch.setattr(widget, "local", list)
    monkeypatch.setattr(widget, "top", lambda: {"items": [{"title": "T", "url": "https://x", "time": "2026-12-12T00:00:00Z"}]})
    good = widget.widget()

    def boom(*a):
        raise NoData("取れない")

    monkeypatch.setattr(widget, "daily", boom)
    monkeypatch.setattr(widget, "top", boom)
    d = widget.widget()
    assert d["indices"].replace(" *", "  ") == good["indices"] and "取得できず" not in d["indices"]  # * は前の値の印
    assert d["news"] == "・T" and d["links"] == ["https://x"]


def test_old_values_are_marked_and_do_not_get_a_new_time(monkeypatch):
    """取れずに前の値を出す行には * を付ける。どの数字も取れなければ、時刻も前のまま（古い数字を新しく見せない）。"""
    clock = ["12/12 10:00"]
    down: set[str] = set()

    def fake_daily(sym):
        if sym in down:
            raise NoData("取れない")
        return _closes(FULL)

    monkeypatch.setattr(widget, "_last_good", {})
    monkeypatch.setattr(widget, "_now", lambda: clock[0])
    monkeypatch.setattr(widget, "daily", fake_daily)
    monkeypatch.setattr(widget, "local", list)
    monkeypatch.setattr(widget, "top", lambda: {"items": []})
    good = widget.widget()
    assert good["updated"] == "12/12 10:00" and "*" not in good["indices"]

    down.add("JPY=X")
    clock[0] = "12/12 10:10"
    d = widget.widget()
    old, new = good["indices"].split("\n"), d["indices"].split("\n")
    assert new[5] == "USDJPY *" + old[5][len("USDJPY  "):]  # 桁はずれない
    assert [x for i, x in enumerate(new) if i != 5] == [x for i, x in enumerate(old) if i != 5]
    assert d["updated"] == "12/12 10:10"  # ほかは新しい

    down.update(s for _, s in widget.WIDGET_ROWS)
    clock[0] = "12/12 10:20"
    d = widget.widget()
    assert d["updated"] == "12/12 10:10" and d["indices"].count("*") == len(widget.WIDGET_ROWS)

    down.clear()
    clock[0] = "12/12 10:30"
    assert widget.widget() == {**good, "updated": "12/12 10:30"}  # 戻れば印も消える
