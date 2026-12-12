"""財務省の国債金利の CSV から 10 年の利回りを読む。外の通信はしない。"""
import pytest

from core import jgb
from core.data import NoData

HEAD = "国債金利情報,,,,,,,,,,,,,,,(単位 : %)\n基準日,1年,2年,3年,4年,5年,6年,7年,8年,9年,10年,15年,20年,25年,30年,40年\n"
NOW = HEAD + "R8.12.9,1,1,1,1,1,1,1,1,1,2.650,3,3,3,3,4\nR8.12.10,1,1,1,1,1,1,1,1,1,2.681,3,3,3,3,4\n,,,,,,,,,,,,,,,\n※最新のcsvデータが…,,,,,,,,,,,,,,,\n"


def test_parse_reads_10y_and_reiwa_dates():
    assert jgb.parse(NOW) == [("2026-12-09", 2.65), ("2026-12-10", 2.681)]  # 令和8年 = 2026年。空行と注記は読まない


def test_parse_skips_blank_cells():
    assert jgb.parse(HEAD + "R8.12.1,1,1,1,1,1,1,1,1,1,-,3,3,3,3,4\n") == []


def test_jgb10_row(monkeypatch):
    monkeypatch.setattr(jgb, "_get", lambda url: NOW)
    monkeypatch.setattr(jgb, "cached", lambda name, f: f())
    assert jgb.jgb10() == {"last": 2.681, "change": pytest.approx(0.031), "change_pct": pytest.approx(1.17, abs=0.01), "as_of": "2026-12-10"}


def test_jgb10_start_of_month_uses_history(monkeypatch):
    first = HEAD + "R8.12.1,1,1,1,1,1,1,1,1,1,2.724,3,3,3,3,4\n"
    past = HEAD.replace("国債金利情報", "国債金利情報") + "R8.11.30,1,1,1,1,1,1,1,1,1,2.71,3,3,3,3,4\n"
    monkeypatch.setattr(jgb, "_get", lambda url: past if url == jgb.ALL_URL else first)
    monkeypatch.setattr(jgb, "cached", lambda name, f: f())
    r = jgb.jgb10()
    assert r["last"] == 2.724 and r["change"] == pytest.approx(0.014) and r["as_of"] == "2026-12-01"


def test_jgb10_nodata(monkeypatch):
    monkeypatch.setattr(jgb, "_get", lambda url: HEAD)
    monkeypatch.setattr(jgb, "cached", lambda name, f: f())
    with pytest.raises(NoData):
        jgb.jgb10()


def test_jgb10_network_error_is_nodata(monkeypatch):
    def down(url):
        raise OSError("つながらない")

    monkeypatch.setattr(jgb, "_get", down)
    monkeypatch.setattr(jgb, "cached", lambda name, f: f())
    with pytest.raises(NoData):
        jgb.jgb10()
