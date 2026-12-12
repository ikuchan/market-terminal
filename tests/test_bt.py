"""BT：バックテストの決まり（docs/ARCHITECTURE.md）を手計算で確かめる。通信はしない。"""
import numpy as np
import pandas as pd
import pytest

from core import bt


def _frame(opens, closes, start="2020-01-01"):
    idx = pd.date_range(start, periods=len(closes), freq="B")
    return pd.DataFrame({"open": opens, "high": np.maximum(opens, closes), "low": np.minimum(opens, closes),
                         "close": closes, "volume": 0}, index=idx, dtype=float)


# --- ルールの読み取り -------------------------------------------------------
@pytest.mark.parametrize("tokens, want", [([], (50, 200)), (["SMA", "20", "100"], (20, 100)), (["sma", "5", "6"], (5, 6))])
def test_parse_rule(tokens, want):
    assert bt.parse_rule(tokens) == want


@pytest.mark.parametrize("tokens", [["SMA", "200", "50"], ["SMA", "50", "50"], ["SMA", "1", "50"], ["SMA", "50", "999"],
                                    ["SMA", "x", "200"], ["RSI", "14"], ["SMA", "50"]])
def test_parse_rule_rejects(tokens):
    with pytest.raises(bt.BadRule):
        bt.parse_rule(tokens)


# --- 先読みしない --------------------------------------------------------------
def test_position_uses_only_past_closes():
    closes = pd.Series([10, 10, 10, 12, 14, 9, 8, 8, 13, 15], dtype=float,
                       index=pd.date_range("2020-01-01", periods=10, freq="B"))
    pos = bt.position(closes, 2, 3)
    for t in range(len(closes)):
        changed = closes.copy()
        changed.iloc[t:] = 1000.0  # t 日以降の終値を変えても
        assert (bt.position(changed, 2, 3).iloc[: t + 1] == pos.iloc[: t + 1]).all()  # t 日までの持ち方は変わらない


# --- 約定と手数料 ---------------------------------------------------------------
def test_fill_next_open_with_fee_round_trip():
    df = _frame(opens=[10, 10, 11, 11, 12, 13], closes=[10, 10, 11, 12, 12, 13])
    pos = pd.Series([False, False, True, True, False, False], index=df.index)  # 3 本目の始値で買い、5 本目の始値で売る
    value = bt.simulate(df, pos)
    shares = 1 / (11 * 1.001)
    assert value.iloc[2] == pytest.approx(shares * 11)  # 買った日の終値で評価
    assert value.iloc[3] == pytest.approx(shares * 12)
    assert value.iloc[-1] == pytest.approx(shares * 12 * 0.999)  # 売りでも 0.1% 引かれる


def test_buy_and_hold_pays_fee_once_at_first_open():
    df = _frame(opens=[100, 105, 110], closes=[102, 108, 120])
    value = bt.simulate(df, pd.Series(True, index=df.index))
    assert value.iloc[-1] == pytest.approx(120 / (100 * 1.001))  # 最後に売らない


# --- 区切りと成績 --------------------------------------------------------------
def test_metrics_hand_computed():
    v = pd.Series([1.0, 1.2, 0.9, 1.1, 1.5], index=pd.date_range("2020-01-01", periods=5, freq="D"))
    m = bt.metrics(v, base=1.0)
    assert m["total_pct"] == pytest.approx(50.0)
    assert m["max_dd_pct"] == pytest.approx(-25.0)  # 1.2 → 0.9


def test_run_splits_last_30pct_and_benchmark_same_bars():
    n = 1200
    rng = np.random.default_rng(0)
    closes = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    df = _frame(opens=closes * 0.999, closes=closes, start="2012-01-02")
    r = bt.run(df, 5, 20, years=10)
    window = df.loc[r["start"]:r["end"]]
    k = len(window) - round(len(window) * 0.3)
    assert r["split"] == window.index[k].strftime("%Y-%m-%d")  # サンプル外の最初の日
    assert [s["segment"] for s in r["rows"]] == ["サンプル外", "サンプル内", "全期間"]  # サンプル外を先に
    times = [p["time"] for p in r["equity"]["strategy"]]
    assert times == [p["time"] for p in r["equity"]["buy_hold"]] == [t.strftime("%Y-%m-%d") for t in window.index]


def test_run_refuses_too_short_history():
    df = _frame(opens=[10.0] * 150, closes=[10.0] * 150)
    with pytest.raises(bt.NoData):
        bt.run(df, 50, 200, years=10)


def test_numbers_are_plain_floats():
    r = bt.metrics(pd.Series([1.0, 1.1], index=pd.date_range("2020-01-01", periods=2)), base=1.0)
    assert all(type(x) is float for x in r.values())


def test_rejects_zero_or_negative_prices(monkeypatch):
    from core.data import NoData

    df = _frame([1.0, 0.5, -0.1, 0.3], [1.0, 0.5, -0.1, 0.3])  # 利回り（日本国債）はマイナスだった時期がある
    monkeypatch.setattr(bt, "daily", lambda *a, **k: df)
    with pytest.raises(NoData, match="0 以下"):
        bt.backtest("JGB10", [])
