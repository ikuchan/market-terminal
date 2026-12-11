"""GP の計算と銘柄の検査。外の通信はしない（取得は差し替える）。"""
import math

import pandas as pd
import pytest

from core import gp as gp_mod
from core.data import BadSymbol, normalize_symbol


@pytest.mark.parametrize("raw, want", [("nvda", "NVDA"), (" 7203.t ", "7203.T"), ("^n225", "^N225"), ("BRK-B", "BRK-B")])
def test_normalize_symbol_accepts(raw, want):
    assert normalize_symbol(raw) == want


@pytest.mark.parametrize("raw", ["", "../etc", "a b", "x/y", "NVDA;rm", "A" * 21, "a..b"])
def test_normalize_symbol_rejects(raw):
    with pytest.raises(BadSymbol):
        normalize_symbol(raw)


def _frame(closes):
    idx = pd.date_range("2024-01-01", periods=len(closes), freq="B")
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 100})


def test_gp_moving_averages(monkeypatch):
    closes = list(range(1, 251))  # 1..250
    monkeypatch.setattr(gp_mod, "daily", lambda s: _frame(closes))
    d = gp_mod.gp("nvda")

    assert d["symbol"] == "NVDA"
    assert len(d["candles"]) == 250
    # MA50 は 50 本目から、MA200 は 200 本目から。それより前の点は出さない（NaN を JSON に入れない）
    assert len(d["ma50"]) == 201 and len(d["ma200"]) == 51
    assert d["ma50"][0] == {"time": d["candles"][49]["time"], "value": 25.5}  # mean(1..50)
    assert d["ma200"][-1]["value"] == pytest.approx(sum(range(51, 251)) / 200)
    assert d["last"] == 250 and d["change"] == 1
    assert d["change_pct"] == round((250 / 249 - 1) * 100, 2)
    assert not any(math.isnan(p["value"]) for p in d["ma50"] + d["ma200"])


def test_cache_refetches_when_unreadable():
    from core import data

    calls = []
    assert data.cached("x", lambda: calls.append(1) or "first") == "first"
    assert data.cached("x", lambda: calls.append(1) or "second") == "first"  # 新しいうちはキャッシュ
    (data.CACHE_DIR / "x.pkl").write_bytes(b"broken")
    assert data.cached("x", lambda: calls.append(1) or "third") == "third"  # 壊れていたら取り直す
    assert len(calls) == 2 and not list(data.CACHE_DIR.glob("*.tmp"))
