"""一覧に無い言葉を、Yahoo の検索（いま上場しているもの）と Haiku（名前の言い換えと関連の銘柄）で探す。外の通信はしない。"""
import pandas as pd
import pytest

from core import ask
from core.data import NoData

ANT = {"symbol": "ANT", "shortname": "Anthropic, PBC", "quoteType": "EQUITY"}


@pytest.fixture
def offline(monkeypatch):
    log = {"haiku": [], "yahoo": []}

    def fake_call(q):
        log["haiku"].append(q)
        return ask.Answer(queries=["Anthropic"], candidates=[
            ask.Candidate(symbol="AMZN", name_ja="アマゾン", reason="Anthropic に出資"),
            ask.Candidate(symbol="FAKE1", name_ja="でたらめ", reason="Yahoo に無い"),
            ask.Candidate(symbol="../etc", name_ja="悪い形", reason="記号の形でない"),
            ask.Candidate(symbol="ANT", name_ja="アンソロピック", reason="重なり"),
        ])

    def fake_yahoo(q):
        log["yahoo"].append(q)
        if q == "Anthropic":
            return [ANT, {"symbol": "X1", "shortname": "投資信託", "quoteType": "MUTUALFUND"},  # 投信などは出さない
                    {"symbol": "ANT.TO", "shortname": "カナダ", "quoteType": "EQUITY"},  # 米国と東京のほかは出さない
                    {"symbol": "ANT.F", "shortname": "ドイツ", "quoteType": "EQUITY"},
                    {"symbol": "ANT39478-USD", "shortname": "株のトークン", "quoteType": "CRYPTOCURRENCY"}]  # 数字入りの暗号資産は株のトークンなので出さない
        return []

    def fake_daily(sym, *a, **k):
        if sym == "FAKE1":
            raise NoData("無い")
        return pd.DataFrame({"close": [1.0, 2.0]})

    monkeypatch.setattr(ask, "_call", fake_call)
    monkeypatch.setattr(ask, "_yahoo", fake_yahoo)
    monkeypatch.setattr(ask, "daily", fake_daily)
    return log


def test_yahoo_listing_first_then_related(offline):
    d = ask.ask("アンソロピック")
    assert [r["symbol"] for r in d["results"]] == ["ANT", "AMZN"]  # Yahoo で見つかった上場銘柄が先。重なりと取れないものは出さない
    assert d["results"][0] == {"kind": "Yahoo の検索", "name": "Anthropic, PBC", "symbol": "ANT", "reason": "「Anthropic」で検索"}
    assert d["results"][1]["kind"] == "Haiku の候補（関連）"
    assert d["source"] == "haiku"


def test_direct_yahoo_hit_skips_haiku(offline):
    d = ask.ask("Anthropic")
    assert [r["symbol"] for r in d["results"]] == ["ANT"] and offline["haiku"] == [] and d["source"] == "yahoo"


def test_haiku_answer_is_kept(offline):
    ask.ask("アンソロピック")
    ask.ask("  アンソロピック ")
    assert offline["haiku"] == ["アンソロピック"]


def test_failure_is_nodata(monkeypatch):
    monkeypatch.setattr(ask, "_yahoo", lambda q: [])

    def boom(q):
        raise RuntimeError("認証が無い")

    monkeypatch.setattr(ask, "_call", boom)
    with pytest.raises(NoData):
        ask.ask("アンソロピック")


def test_dispatch_asks_only_when_catalog_has_nothing(monkeypatch):
    from fastapi.testclient import TestClient

    from api import main

    asked = []
    monkeypatch.setattr(main, "ask", lambda q: asked.append(q) or {"query": q, "results": [], "source": "haiku"})
    c = TestClient(main.app)
    assert c.get("/api/cmd", params={"q": "トヨタ"}).json()["data"].get("source") is None  # 一覧で足りれば聞かない
    r = c.get("/api/cmd", params={"q": "ほげほげ"})
    assert r.status_code == 200 and r.json()["type"] == "search" and asked == ["ほげほげ"]


def test_suggest_is_local_and_short(monkeypatch):
    from fastapi.testclient import TestClient

    from api import main

    monkeypatch.setattr(main, "ask", lambda q: pytest.fail("候補の表示で外に聞かない"))
    c = TestClient(main.app)
    d = c.get("/api/suggest", params={"q": "株"}).json()
    assert 0 < len(d["results"]) <= main.SUGGEST_LIMIT and d["ask"] is False
    assert c.get("/api/suggest", params={"q": "ほげほげ"}).json() == {"results": [], "ask": True}
    assert c.get("/api/suggest", params={"q": "NVDA GP"}).json()["ask"] is False  # コマンドの形なら聞かない
