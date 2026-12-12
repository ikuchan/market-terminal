"""検索窓の文字列検索（暗号資産・日米の主要株価・日米の国債）。外の通信はしない。"""
from fastapi.testclient import TestClient

from core import search
from core.data import normalize_symbol


def syms(q):
    return [r["symbol"] for r in search.search(q)["results"]]


def test_catalog_symbols_are_unique_and_valid():
    s = [r[2] for r in search.CATALOG]
    assert len(s) == len(set(s))
    for x in s:
        assert normalize_symbol(x) == x


def test_japanese_names_hiragana_and_fullwidth():
    assert syms("トヨタ") == ["7203.T"]
    assert syms("とよた") == ["7203.T"]  # ひらがなでも
    assert syms("ＮＶＤＡ") == ["NVDA"]  # 全角でも
    assert syms("ソラナ") == ["SOL-JPY"]
    assert syms("solana") == ["SOL-JPY"]  # 大文字小文字を問わない


def test_user_words():
    assert syms("SP500") == ["^GSPC"]
    assert syms("225") == ["^N225"]
    assert syms("USGG10") == ["^TNX"]
    assert syms("JPGG10") == ["JGB10"]
    assert syms("7203") == ["7203.T"]  # 証券コード


def test_category_and_all_tokens():
    assert set(syms("暗号資産")) >= {"BTC-JPY", "ETH-JPY", "SOL-JPY"}
    assert set(syms("日本国債")) == {"JGB2", "JGB5", "JGB10", "JGB20", "JGB30", "JGB40"}
    assert set(syms("米国債")) >= {"^TNX", "^TYX"}
    assert syms("米国債 10年") == ["^TNX"]  # 語はすべて当たるものだけ
    assert len(syms("日本株")) >= 15 and len(syms("米国株")) >= 15


def test_unknown_word_and_plain_symbol():
    assert syms("ほげほげ") == []
    assert syms("IBM") == ["IBM"]  # 一覧に無くても記号の形ならそのまま出す（押すと GP）
    assert syms("ibm gp extra") == []
    assert syms("GP") == []  # コマンドの語は記号にしない


def test_dispatch():
    from api import main

    c = TestClient(main.app)
    r = c.get("/api/cmd", params={"q": "トヨタ"})
    assert r.status_code == 200 and r.json()["type"] == "search"
    r = c.get("/api/cmd", params={"q": "ほげほげ"})  # 一覧に無い → Haiku に聞く（テストでは失敗させてある）
    assert r.status_code == 404 and "Haiku" in r.json()["error"]



def test_commands_win(monkeypatch):
    from api import main

    monkeypatch.setattr(main, "top", lambda: {"symbol": "主要", "items": []})
    assert TestClient(main.app).get("/api/cmd", params={"q": "N"}).json()["type"] == "n"  # N は検索にしない


def test_exact_symbol_first():
    assert syms("V")[0] == "V" and syms("MA")[0] == "MA"  # 短い記号は、記号がそのまま一致するものを先に


def test_kanji_names_by_reading():
    assert syms("にんてんどう") == ["7974.T"] and syms("ひたち") == ["6501.T"]


def test_anthropic_is_listed():
    assert syms("アンソロピック") == ["ANT"]  # 2026-11-19 に Nasdaq に上場
