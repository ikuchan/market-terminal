"""地域のニュース（Google ニュースの RSS）。外の通信はしない。"""
import json

import pytest
from fastapi.testclient import TestClient

from core import localnews, widget

RSS = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>
<item><title>パークハイアットが開業 - VIETJO</title><link>https://news.google.com/a1</link>
<pubDate>Thu, 10 Dec 2026 08:00:00 GMT</pubDate><source url="https://v">VIETJO</source></item>
<item><title>店の天気 - tenki.jp</title><link>https://news.google.com/a2</link>
<pubDate>Fri, 11 Dec 2026 08:00:00 GMT</pubDate><source url="https://t">tenki.jp</source></item>
<item><title>電力を確保 - NNA</title><link>https://news.google.com/a3</link>
<pubDate>Sat, 12 Dec 2026 01:00:00 GMT</pubDate><source url="https://n">NNA</source></item>
<item><title>危ないリンク - X</title><link>javascript:alert(1)</link>
<pubDate>Sat, 12 Dec 2026 02:00:00 GMT</pubDate><source url="https://x">X</source></item>
</channel></rss>"""


def test_parse_drops_source_suffix_ads_and_bad_links():
    items = localnews.parse(RSS)
    assert [i["title"] for i in items] == ["電力を確保", "パークハイアットが開業"]  # 新しい順
    assert items[0] == {"time": "2026-12-12T01:00:00Z", "title": "電力を確保", "url": "https://news.google.com/a3",
                        "source": "NNA"}


def test_parse_bad_xml_is_empty():
    assert localnews.parse("<html>not rss") == []


def test_queries_from_local_file(tmp_path, monkeypatch):
    f = tmp_path / "config.local.json"
    monkeypatch.setattr(localnews, "QUERIES_FILE", f)
    assert localnews.queries() == []  # ファイルが無ければ地域のニュースは出さない
    f.write_text(json.dumps({"local_news": ["地名A", "地名B"]}), encoding="utf-8")
    assert localnews.queries() == ["地名A", "地名B"]


def test_local_takes_newest_per_query_and_skips_failures(monkeypatch):
    monkeypatch.setattr(localnews, "queries", lambda: ["を", "B"])

    def fake_get(q):
        if q == "B":
            raise OSError("つながらない")
        return RSS

    monkeypatch.setattr(localnews, "_get", fake_get)
    assert [i["title"] for i in localnews.local()] == ["電力を確保"]  # 見出しにその言葉があるもの全部


def test_local_keeps_only_titles_with_the_word(monkeypatch):
    monkeypatch.setattr(localnews, "queries", lambda: ["開業"])  # 本文にしか言葉が無い記事は、関係の薄いものが多い
    monkeypatch.setattr(localnews, "_get", lambda q: RSS)
    assert [i["title"] for i in localnews.local()] == ["パークハイアットが開業"]


def _item(title, time):
    return {"title": title, "url": f"https://x/{title}", "time": time}


def test_widget_puts_random_local_news_on_top(monkeypatch):
    market = [_item(f"M{i}", f"2026-12-12T{i % 24:02d}:00:00Z") for i in range(24)] * 2  # 同じ記事が並んでも数だけ
    market.sort(key=lambda i: i["time"], reverse=True)
    a = [_item(f"A{i}", f"2026-12-1{i}T08:00:00Z") | {"q": "A"} for i in range(3)]  # 言葉 A の見出し（A2 が 12 日で新しい）
    b = [_item("B0", "2026-12-12T20:30:00Z") | {"q": "B"}, _item("B1", "2026-12-09T08:00:00Z") | {"q": "B"}]
    monkeypatch.setattr(widget, "daily", lambda sym: (_ for _ in ()).throw(widget.NoData("x")))
    monkeypatch.setattr(widget, "top", lambda: {"items": market})
    monkeypatch.setattr(widget, "local", lambda: a + b)
    monkeypatch.setattr(widget.random, "choice", lambda g: g[-1])  # ランダムの代わりに、決まったものを選ぶ
    monkeypatch.setattr(widget.random, "sample", lambda pool, k: pool[:k])
    news = widget.widget()["news"].split("\n")
    assert len(news) == widget.WIDGET_NEWS
    # 言葉ごとに 1 本ずつ（A2・B1）、残りの 1 本は残りから（A0）。いちばん上に
    assert news[:3] == ["・A2", "・B1", "・A0"]
    # その下は市場と残りの地域を新しい順に。B0（12 日 20:30）は新しいので入り、A1（11 日）は古いので入らない
    assert news.index("・M21") < news.index("・B0") < news.index("・M20") and "・A1" not in news


def test_widget_with_few_local_news(monkeypatch):
    monkeypatch.setattr(widget, "daily", lambda sym: (_ for _ in ()).throw(widget.NoData("x")))
    monkeypatch.setattr(widget, "top", lambda: {"items": [_item("M", "2026-12-12T00:00:00Z")]})
    monkeypatch.setattr(widget, "local", lambda: [_item("L", "2026-12-10T00:00:00Z")])
    assert widget.widget()["news"] == "・L\n・M"  # 3 本に足りなければ、あるだけ


@pytest.mark.parametrize("boom", [OSError, RuntimeError])
def test_widget_survives_local_failure(monkeypatch, boom):
    def fail():
        raise boom("x")

    monkeypatch.setattr(widget, "daily", lambda sym: (_ for _ in ()).throw(widget.NoData("x")))
    monkeypatch.setattr(widget, "top", lambda: {"items": [_item("M", "2026-12-12T00:00:00Z")]})
    monkeypatch.setattr(widget, "local", fail)
    assert widget.widget()["news"] == "・M"


def test_widget_returns_links_in_the_same_order(monkeypatch):
    monkeypatch.setattr(widget, "daily", lambda sym: (_ for _ in ()).throw(widget.NoData("x")))
    monkeypatch.setattr(widget, "top", lambda: {"items": [_item("M", "2026-12-12T00:00:00Z")]})
    monkeypatch.setattr(widget, "local", lambda: [_item("L", "2026-12-12T01:00:00Z") | {"title": "L\nL"}])
    d = widget.widget()
    assert d["news"] == "・L L\n・M" and d["links"] == ["https://x/L", "https://x/M"]  # 見出しの中の改行で行がずれない


def test_local_news_for_one_word(monkeypatch):
    monkeypatch.setattr(localnews, "_get", lambda q: RSS)
    d = localnews.local_news("を")
    assert d["symbol"] == "を" and [i["title"] for i in d["items"]] == ["電力を確保"]
    with pytest.raises(localnews.NoData):
        localnews.local_news("見出しに無い言葉")


def test_matching_words_fold_kana(monkeypatch):
    monkeypatch.setattr(localnews, "queries", lambda: ["ダナン", "府中"])
    assert localnews.matching("だな") == ["ダナン"]  # 打っている途中・ひらがなでも
    assert localnews.matching("府中市") == ["府中"]  # 言葉を含む入力でも
    assert localnews.matching("") == [] and localnews.matching("NVDA") == []
    assert localnews.matching("だな", whole=True) == []  # 確定（Enter）は言葉がまるごと入っているときだけ
    assert localnews.matching("府中市", whole=True) == ["府中"]


def test_cmd_and_suggest_use_local_words(monkeypatch):
    from api import main

    monkeypatch.setattr(localnews, "queries", lambda: ["ダナン"])
    monkeypatch.setattr(localnews, "_get", lambda q: RSS.replace("開業", "ダナン"))
    c = TestClient(main.app)
    r = c.get("/api/cmd", params={"q": "だなん"})
    assert r.status_code == 200 and r.json()["type"] == "n"
    assert [i["title"] for i in r.json()["data"]["items"]] == ["パークハイアットがダナン"]
    s = c.get("/api/suggest", params={"q": "ダ"}).json()
    assert s["results"][0] == {"kind": "地域のニュース", "name": "ダナン", "symbol": "", "cmd": "ダナン"}
