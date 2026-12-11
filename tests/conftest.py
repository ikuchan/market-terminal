import pytest

from core import data


@pytest.fixture(autouse=True)
def _cache_in_tmp(tmp_path, monkeypatch):
    """テストは本物の cache/ を読み書きしない（前のテストの結果を読んでしまう）。"""
    monkeypatch.setattr(data, "CACHE_DIR", tmp_path / "cache")
