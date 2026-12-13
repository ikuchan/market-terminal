import pytest

from core import data


@pytest.fixture(autouse=True)
def _cache_in_tmp(tmp_path, monkeypatch):
    """テストは本物の cache/ を読み書きしない（前のテストの結果を読んでしまう）。"""
    monkeypatch.setattr(data, "CACHE_DIR", tmp_path / "cache")


@pytest.fixture(autouse=True)
def _fresh_translate_state(monkeypatch):
    """翻訳の止め時計をテストごとに戻す。本物の Claude を呼ばないよう、既定で失敗させておく。"""
    from core import translate

    monkeypatch.setattr(translate, "_paused_until", 0.0)

    def no_network(titles):
        raise AssertionError("テストから Claude を呼ばない")

    monkeypatch.setattr(translate, "_call", no_network)


@pytest.fixture(autouse=True)
def _no_real_haiku_search(monkeypatch):
    """検索の Haiku も、テストから本物を呼ばない（既定で失敗させる）。"""
    from core import ask

    def no_network(q):
        raise AssertionError("テストから Claude を呼ばない")

    monkeypatch.setattr(ask, "_call", no_network)

    def no_yahoo(q):
        raise AssertionError("テストから Yahoo の検索を呼ばない")

    monkeypatch.setattr(ask, "_yahoo", no_yahoo)


@pytest.fixture(autouse=True)
def _no_real_local_news(tmp_path, monkeypatch):
    """地域のニュース：本物の config.local.json を読まず、Google ニュースも呼ばない。"""
    from core import localnews

    monkeypatch.setattr(localnews, "QUERIES_FILE", tmp_path / "no-config.local.json")

    def no_network(q):
        raise AssertionError("テストから Google ニュースを呼ばない")

    monkeypatch.setattr(localnews, "_get", no_network)


@pytest.fixture(autouse=True)
def _fresh_widget_memory(monkeypatch):
    """ウィジェットが覚えている「前に取れた値」をテストごとに空にする。"""
    from core import widget

    monkeypatch.setattr(widget, "_last_good", {})
