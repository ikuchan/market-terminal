"""財務省の国債金利の CSV から利回りを読む。外の通信はしない。"""
import pytest

from core import data, jgb
from core.data import NoData

HEAD = "国債金利情報,,,,,,,,,,,,,,,(単位 : %)\n基準日,1年,2年,3年,4年,5年,6年,7年,8年,9年,10年,15年,20年,25年,30年,40年\n"
PAST = HEAD + "H27.1.5,-0.017,-0.027,0,0,0.022,0,0,0,0,0.326,0,1.06,0,1.272,1.392\nR8.11.30,1,1.8,1,1,2.0,1,1,1,1,2.71,3,3,3,3,-\n"
NOW = HEAD + "R8.12.9,1,1.81,1,1,2.1,1,1,1,1,2.650,3,3,3,3,4\nR8.12.10,1,1.82,1,1,2.2,1,1,1,1,2.681,3,3,3,3,4\n,,,,,,,,,,,,,,,\n※最新のcsvデータが…,,,,,,,,,,,,,,,\n"


def test_parse_all_tenors_reiwa_heisei_and_blanks():
    df = jgb.parse(PAST)
    assert list(df.index.strftime("%Y-%m-%d")) == ["2015-01-05", "2026-11-30"]  # 平成27年 = 2015年
    assert df.loc["2015-01-05", 2] == -0.027 and df.loc["2026-11-30", 10] == 2.71  # 列は年限（年）
    assert df[40].isna().iloc[-1]  # 「-」は欠け


def _offline(monkeypatch):
    monkeypatch.setattr(jgb, "_get", lambda url: PAST if url == jgb.ALL_URL else NOW)
    monkeypatch.setattr(jgb, "cached", lambda name, f: f())


def test_curve_joins_history_and_this_month(monkeypatch):
    _offline(monkeypatch)
    assert list(jgb.curve()[10]) == [0.326, 2.71, 2.65, 2.681]


def test_jgb10_row(monkeypatch):
    _offline(monkeypatch)
    assert jgb.jgb10() == {"last": 2.681, "change": pytest.approx(0.031), "change_pct": pytest.approx(1.17, abs=0.01), "as_of": "2026-12-10"}


def test_daily_jgb_is_flat_bars(monkeypatch):
    _offline(monkeypatch)
    monkeypatch.setattr(data, "cached", lambda name, f: f())
    df = data.daily("JGB2", start="2020-01-01")
    assert list(df["close"]) == [1.8, 1.81, 1.82]  # 2015 年は start より前
    assert (df["open"] == df["close"]).all() and (df["high"] == df["close"]).all()


def test_daily_unknown_tenor(monkeypatch):
    _offline(monkeypatch)
    monkeypatch.setattr(data, "cached", lambda name, f: f())
    with pytest.raises(NoData):
        data.daily("JGB50")  # 財務省の表に無い年限


def test_network_error_is_nodata(monkeypatch):
    def down(url):
        raise OSError("つながらない")

    monkeypatch.setattr(jgb, "_get", down)
    monkeypatch.setattr(jgb, "cached", lambda name, f: f())
    with pytest.raises(NoData):
        jgb.jgb10()


@pytest.mark.parametrize("body", ["<html>メンテナンス中</html>", HEAD])
def test_bad_or_empty_csv_is_nodata(monkeypatch, body):
    monkeypatch.setattr(jgb, "_get", lambda url: body)
    monkeypatch.setattr(jgb, "cached", lambda name, f: f())
    with pytest.raises(NoData):
        jgb.jgb10()
