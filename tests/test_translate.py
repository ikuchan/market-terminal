"""ニュースの見出しの翻訳。Claude は呼ばない（_call を差し替える）。"""
import pandas as pd

from core import news as news_mod
from core import translate


def test_translates_only_missing_titles_and_caches(monkeypatch):
    calls = []

    def fake_call(titles):
        calls.append(list(titles))
        return [f"訳:{t}" for t in titles]

    monkeypatch.setattr(translate, "_call", fake_call)
    assert translate.to_japanese(["A", "B"]) == {"A": "訳:A", "B": "訳:B"}
    assert translate.to_japanese(["B", "C"]) == {"B": "訳:B", "C": "訳:C"}
    assert calls == [["A", "B"], ["C"]]  # B は二度訳さない


def test_failure_returns_no_translation_and_pauses(monkeypatch):
    calls = []

    def boom(titles):
        calls.append(1)
        raise RuntimeError("認証なし")

    monkeypatch.setattr(translate, "_call", boom)
    assert translate.to_japanese(["A"]) == {}
    assert translate.to_japanese(["A"]) == {}
    assert len(calls) == 1  # 失敗したらしばらく呼ばない（要求のたびに失敗を待たせない）


def test_wrong_count_is_discarded(monkeypatch):
    monkeypatch.setattr(translate, "_call", lambda titles: ["一つだけ"])
    assert translate.to_japanese(["A", "B"]) == {}  # 数が合わない訳は、どれがどれか分からないので捨てる


def test_news_attaches_japanese_title(monkeypatch):
    idx = pd.to_datetime(["2026-12-01 10:00Z", "2026-12-02 10:00Z"])
    raw = pd.DataFrame({"title": ["Old", "New"], "url": ["https://x/1", "https://x/2"], "source": ["S", "S"]},
                       index=pd.Index(idx, name="date"))
    monkeypatch.setattr(news_mod, "_fetch", lambda s: raw)
    monkeypatch.setattr(news_mod, "to_japanese", lambda titles: {"New": "新しい"})
    items = news_mod.news("NVDA")["items"]
    assert items[0]["title"] == "New" and items[0]["title_ja"] == "新しい"
    assert "title_ja" not in items[1]  # 訳が無ければ原文だけ
