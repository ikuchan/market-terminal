"""N（ニュース）と WEI（世界の主要指数）、コマンドの振り分け。外の通信はしない。"""
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from core import news as news_mod
from core import wei as wei_mod
from core.data import NoData


def _raw_news():
    idx = pd.to_datetime(["2026-12-01 10:00Z", "2026-12-03 09:00Z", "2026-12-02 08:00Z", "2026-12-04 07:00Z"])
    return pd.DataFrame(
        {
            "title": ["古い", "いちばん新しい", "まんなか", "危ないリンク"],
            "url": ["https://a.example/1", "https://a.example/2", "http://a.example/3", "javascript:alert(1)"],
            "source": ["A", "B", "C", "D"],
        },
        index=pd.Index(idx, name="date"),
    )


def test_news_newest_first_and_only_http_links(monkeypatch):
    monkeypatch.setattr(news_mod, "_fetch", lambda s: _raw_news())
    d = news_mod.news("nvda")
    assert d["symbol"] == "NVDA"
    assert [i["title"] for i in d["items"]] == ["いちばん新しい", "まんなか", "古い"]  # javascript: は捨てる
    assert d["items"][0] == {"time": "2026-12-03T09:00:00Z", "title": "いちばん新しい", "url": "https://a.example/2", "source": "B"}


def test_news_empty_is_nodata(monkeypatch):
    monkeypatch.setattr(news_mod, "_fetch", lambda s: _raw_news().iloc[0:0])
    with pytest.raises(NoData):
        news_mod.news("nvda")


def _closes(*closes):
    idx = pd.date_range("2026-12-01", periods=len(closes), freq="B")
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 0})


def test_wei_rows_keep_order_and_survive_one_failure(monkeypatch):
    def fake_daily(sym):
        if sym == "^BAD":
            raise NoData("取れない")
        return _closes(100.0, 110.0) if sym == "^UP" else _closes(200.0, 190.0)

    monkeypatch.setattr(wei_mod, "daily", fake_daily)
    monkeypatch.setattr(wei_mod, "INDICES", [("米", "上がる", "^UP"), ("欧", "取れない", "^BAD"), ("日", "下がる", "^DOWN")])
    rows = wei_mod.wei()["rows"]
    assert [r["symbol"] for r in rows] == ["^UP", "^BAD", "^DOWN"]
    assert rows[0] == {"region": "米", "name": "上がる", "symbol": "^UP", "last": 110.0, "change": 10.0,
                            "change_pct": 10.0, "as_of": "2026-12-02"}
    assert rows[1]["error"] and "last" not in rows[1]
    assert rows[2]["change"] == -10.0 and rows[2]["change_pct"] == -5.0


@pytest.fixture
def client(monkeypatch):
    from api import main

    monkeypatch.setattr(main, "gp", lambda s: {"kind": "gp", "s": s})
    monkeypatch.setattr(main, "news", lambda s: {"kind": "n", "s": s})
    monkeypatch.setattr(main, "wei", lambda: {"kind": "wei"})
    return TestClient(main.app)  # with を使わない＝起動時の OpenBB 読み込みを走らせない


@pytest.mark.parametrize(
    "q, want",
    [
        ("NVDA GP", {"type": "gp", "data": {"kind": "gp", "s": "NVDA"}}),
        ("7203.t n", {"type": "n", "data": {"kind": "n", "s": "7203.t"}}),
        (" wei ", {"type": "wei", "data": {"kind": "wei"}}),
    ],
)
def test_cmd_dispatch(client, q, want):
    r = client.get("/api/cmd", params={"q": q})
    assert r.status_code == 200 and r.json() == want


def test_cmd_unknown(client):
    r = client.get("/api/cmd", params={"q": "WEI NVDA"})  # コマンドの語を含むものは Haiku に聞かず、知らないコマンドに
    assert r.status_code == 400 and "知らないコマンド" in r.json()["error"]


@pytest.mark.parametrize(
    "q, want",
    [
        ("NVDA BT", {"type": "bt", "data": {"kind": "bt", "s": "NVDA", "rule": []}}),
        ("7203.t bt sma 20 100", {"type": "bt", "data": {"kind": "bt", "s": "7203.t", "rule": ["sma", "20", "100"]}}),
    ],
)
def test_cmd_bt_dispatch(client, monkeypatch, q, want):
    from api import main

    monkeypatch.setattr(main, "backtest", lambda s, rule: {"kind": "bt", "s": s, "rule": rule})
    r = client.get("/api/cmd", params={"q": q})
    assert r.status_code == 200 and r.json() == want


def test_cmd_bt_bad_rule_is_400(client):
    r = client.get("/api/cmd", params={"q": "NVDA BT SMA 200 50"})
    assert r.status_code == 400 and "SMA" in r.json()["error"]


@pytest.mark.parametrize("q", ["NVDA GP X", "WEI X", "GP", ""])
def test_cmd_extra_or_missing_words_are_unknown(client, q):
    assert client.get("/api/cmd", params={"q": q}).status_code in (400, 422)


def _one(title, when, url):
    return pd.DataFrame({"title": [title], "url": [url], "source": ["S"]},
                        index=pd.Index(pd.to_datetime([when]), name="date"))


def test_top_merges_dedupes_sorts_and_survives_failure(monkeypatch):
    raw = {
        "^A": _one("A の記事", "2026-12-01 10:00Z", "https://x/a"),
        "^B": _one("共通の記事", "2026-12-03 10:00Z", "https://x/same"),
        "^C": _one("共通の記事", "2026-12-03 10:00Z", "https://x/same"),
    }

    def fake_fetch(s):
        if s == "^BAD":
            raise NoData("取れない")
        return raw[s]

    monkeypatch.setattr(news_mod, "_fetch", fake_fetch)
    monkeypatch.setattr(news_mod, "TOP_SYMBOLS", ("^A", "^BAD", "^B", "^C"))
    monkeypatch.setattr(news_mod, "to_japanese", lambda titles: {"A の記事": "訳A"})
    d = news_mod.top()
    assert [(i["title"], i["symbol"]) for i in d["items"]] == [("共通の記事", "^B"), ("A の記事", "^A")]  # 重複は一つ
    assert d["items"][1]["title_ja"] == "訳A"


def test_top_all_failed_is_nodata(monkeypatch):
    def boom(s):
        raise NoData("取れない")

    monkeypatch.setattr(news_mod, "_fetch", boom)
    with pytest.raises(NoData):
        news_mod.top()


def test_cmd_bare_n_is_top(client, monkeypatch):
    from api import main

    monkeypatch.setattr(main, "top", lambda: {"kind": "top"})
    r = client.get("/api/cmd", params={"q": " n "})
    assert r.status_code == 200 and r.json() == {"type": "n", "data": {"kind": "top"}}
