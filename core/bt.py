"""BT：バックテスト。決まりは docs/ARCHITECTURE.md の「バックテストの決まり」。

本人の決定：片道 0.1%（手数料とスリッページ）、シグナルの次の足で約定、比較の相手は 10 年のバイ・アンド・ホールド、
最後の 30% はサンプル外。
開発の側で仮に置いたこと（同じ文書に一覧）：約定は次の足の始値、配当も調整した値、比較の相手は同じ銘柄を初日の始値で
買って最後に売らない、長期線が引けてからを期間にする、など。
"""
from __future__ import annotations

import pandas as pd

from .data import NoData, daily, normalize_symbol

FEE = 0.001  # 片道（手数料＋スリッページ）
YEARS = 10
OOS_SHARE = 0.3
MIN_BARS = 250  # 期間がこれより短ければ出さない
DEFAULT_RULE = (50, 200)
MAX_PERIOD = 400
START = "2013-01-01"  # 10 年の期間の前に、長い移動平均を温める分を取る


class BadRule(ValueError):
    pass


def parse_rule(tokens: list[str]) -> tuple[int, int]:
    """[] → 既定（SMA 50 200）。["SMA", 短, 長]。"""
    if not tokens:
        return DEFAULT_RULE
    usage = f"ルールは SMA <短> <長>（2 ≦ 短 < 長 ≦ {MAX_PERIOD}。例 SMA 50 200）"
    if len(tokens) != 3 or tokens[0].upper() != "SMA" or not (tokens[1].isdigit() and tokens[2].isdigit()):
        raise BadRule(usage)
    fast, slow = int(tokens[1]), int(tokens[2])
    if not 2 <= fast < slow <= MAX_PERIOD:
        raise BadRule(usage)
    return fast, slow


def position(close: pd.Series, fast: int, slow: int) -> pd.Series:
    """その日に持っているか。前の日の終値で 短期線 > 長期線 なら、その日の始値から持つ（先読みしない）。"""
    state = close.rolling(fast).mean() > close.rolling(slow).mean()  # 線が無い間は False
    return state.shift(1, fill_value=False).astype(bool)


def simulate(df: pd.DataFrame, pos: pd.Series) -> pd.Series:
    """持ち方の列どおりに、始値で売り買いしたときの資産（初めを 1 とし、終値で評価）。"""
    import vectorbt as vbt

    pf = vbt.Portfolio.from_signals(df["close"], entries=pos, exits=~pos, price=df["open"], fees=FEE,
                                    init_cash=1.0, freq="1D")
    return pf.value()


def metrics(v: pd.Series, base: float) -> dict:
    """base から v の最後までの成績。年率は 1 年 = 252 本で数える。"""
    total = v.iloc[-1] / base - 1
    path = pd.concat([pd.Series([base]), v.reset_index(drop=True)])
    dd = (path / path.cummax() - 1).min()
    return {
        "total_pct": round(float(total) * 100, 2),
        "cagr_pct": round(float((1 + total) ** (252 / len(v)) - 1) * 100, 2),
        "max_dd_pct": round(float(dd) * 100, 2),
    }


def _activity(pos: pd.Series, before: bool) -> dict:
    entries = int((pos & ~pos.shift(1, fill_value=before)).sum())
    return {"trades": entries, "exposure_pct": round(float(pos.mean()) * 100, 1)}


def run(df: pd.DataFrame, fast: int, slow: int, years: int = YEARS) -> dict:
    last = df.index[-1]
    if len(df) <= slow:
        raise NoData("長い移動平均を出すだけの日足がありません")
    start = max(last - pd.DateOffset(years=years), df.index[slow])  # 線が引けてからを期間にする
    window = df.loc[start:]
    if len(window) < MIN_BARS:
        raise NoData(f"期間が短すぎます（{len(window)} 本）")

    pos_all = position(df["close"], fast, slow)
    pos = pos_all.loc[window.index]
    hold = pd.Series(True, index=window.index)
    strat, bh = simulate(window, pos), simulate(window, hold)

    k = len(window) - round(len(window) * OOS_SHARE)
    # （名前、範囲、成績の基準の値、戦略・ホールドがその前の日に持っていたか）。期間の初日に持てば 1 回と数える
    segments = [
        ("サンプル外", slice(k, None), strat.iloc[k - 1], bh.iloc[k - 1], bool(pos.iloc[k - 1]), True),
        ("サンプル内", slice(0, k), 1.0, 1.0, False, False),
        ("全期間", slice(0, None), 1.0, 1.0, False, False),
    ]
    rows = []
    for name, sl, s_base, b_base, s_before, b_before in segments:
        p = pos.iloc[sl]
        rows.append({
            "segment": name,
            "start": p.index[0].strftime("%Y-%m-%d"),
            "end": p.index[-1].strftime("%Y-%m-%d"),
            "strategy": metrics(strat.iloc[sl], s_base) | _activity(p, s_before),
            "buy_hold": metrics(bh.iloc[sl], b_base) | _activity(hold.iloc[sl], b_before),
        })

    def points(v: pd.Series) -> list[dict]:
        return [{"time": t.strftime("%Y-%m-%d"), "value": round(float(x), 5)} for t, x in v.items()]

    return {
        "start": window.index[0].strftime("%Y-%m-%d"),
        "split": window.index[k].strftime("%Y-%m-%d"),
        "end": window.index[-1].strftime("%Y-%m-%d"),
        "years": round(len(window) / 252, 1),
        "rows": rows,
        "equity": {"strategy": points(strat), "buy_hold": points(bh)},
    }


def backtest(symbol: str, rule_tokens: list[str]) -> dict:
    fast, slow = parse_rule(rule_tokens)
    s = normalize_symbol(symbol)
    df = daily(s, start=START, adjusted=True)
    if (df[["open", "close"]] <= 0).any().any():  # 売り買いの値にならない（利回りは 0 以下だった時期がある）
        raise NoData(f"{s} は値が 0 以下の日があるので、バックテストできません（利回りなど）")
    return {"symbol": s, "rule": f"SMA {fast} {slow}", "fee_pct": FEE * 100} | run(df, fast, slow)


def warm_up() -> None:
    """vectorbt は初回の計算で 10 秒ほどかけて下ごしらえ（numba のコンパイル）をする。起動時に済ませておく。"""
    idx = pd.date_range("2020-01-01", periods=3, freq="B")
    df = pd.DataFrame({"open": [1.0, 1.0, 1.0], "close": [1.0, 1.0, 1.0]}, index=idx)
    simulate(df, pd.Series([False, True, False], index=idx))
