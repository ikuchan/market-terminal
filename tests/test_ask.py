"""一覧に無い言葉を Haiku に聞いて、記号の候補を出す。外の通信はしない（Haiku と Yahoo は差し替え）。"""
import pandas as pd
import pytest

from core import ask
from core.data import NoData


@pytest.fixture
def offline(monkeypatch, tmp_path):
    monkeypatch.setattr(ask.data, "CACHE_DIR", tmp_path)
    calls = []

    def fake_call(q):
        calls.append(q)
        return ask.Answer(note="Anthropic は非上場", candidates=[
            ask.Candidate(symbol="AMZN", name_ja="アマゾン", reason="Anthropic に出資"),
            ask.Candidate(symbol="GOOGL", name_ja="アルファベット", reason="Anthropic に出資"),
            ask.Candidate(symbol="FAKE1", name_ja="でたらめ", reason="Yahoo に無い"),
            ask.Candidate(symbol="../etc", name_ja="悪い形", reason="記号の形でない"),
        ])

    def fake_daily(sym, *a, **k):
        if sym == "FAKE1":
            raise NoData("無い")
        return pd.DataFrame({"close": [1.0, 2.0]})

    monkeypatch.setattr(ask, "_call", fake_call)
    monkeypatch.setattr(ask, "daily", fake_daily)
    return calls


def test_keeps_only_real_symbols(offline):
    d = ask.ask("アンソロピック")
    assert [r["symbol"] for r in d["results"]] == ["AMZN", "GOOGL"]  # Yahoo に無いものと、形の悪いものは出さない
    assert d["results"][0] == {"kind": "Haiku の候補", "name": "アマゾン", "symbol": "AMZN", "reason": "Anthropic に出資"}
    assert d["note"] == "Anthropic は非上場" and d["source"] == "haiku"


def test_same_words_are_asked_once(offline):
    ask.ask("アンソロピック")
    ask.ask("  アンソロピック ")  # 前後の空白は同じ言葉
    assert offline == ["アンソロピック"]


def test_failure_is_nodata(monkeypatch, tmp_path):
    monkeypatch.setattr(ask.data, "CACHE_DIR", tmp_path)

    def boom(q):
        raise RuntimeError("認証が無い")

    monkeypatch.setattr(ask, "_call", boom)
    with pytest.raises(NoData):
        ask.ask("アンソロピック")


def test_dispatch_asks_only_when_catalog_has_nothing(monkeypatch):
    from fastapi.testclient import TestClient

    from api import main

    asked = []
    monkeypatch.setattr(main, "ask", lambda q: asked.append(q) or {"query": q, "results": [], "note": "無い", "source": "haiku"})
    c = TestClient(main.app)
    assert c.get("/api/cmd", params={"q": "トヨタ"}).json()["data"].get("source") is None  # 一覧で足りれば聞かない
    r = c.get("/api/cmd", params={"q": "アンソロピック"})
    assert r.status_code == 200 and r.json()["type"] == "search" and asked == ["アンソロピック"]


def test_suggest_is_local_and_short(monkeypatch):
    from fastapi.testclient import TestClient

    from api import main

    monkeypatch.setattr(main, "ask", lambda q: pytest.fail("候補の表示で Haiku を呼ばない"))
    c = TestClient(main.app)
    d = c.get("/api/suggest", params={"q": "株"}).json()
    assert 0 < len(d["results"]) <= main.SUGGEST_LIMIT and d["ask"] is False
    d = c.get("/api/suggest", params={"q": "アンソロピック"}).json()
    assert d == {"results": [], "ask": True}  # 一覧に無い → 「Enter で Haiku に聞く」を出す
    assert c.get("/api/suggest", params={"q": "NVDA GP"}).json()["ask"] is False  # コマンドの形なら聞かない
