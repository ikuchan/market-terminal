"""アプリの自動更新の置き場（PC → スマホ）。出すのは版の知らせと APK の 2 つだけ。"""
from fastapi.testclient import TestClient

from api import main


def test_serves_only_the_release_files(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "APP_DIR", tmp_path)
    (tmp_path / "version.txt").write_text("19 0.19 abc\n")
    (tmp_path / "mkt.apk").write_bytes(b"PK")
    (tmp_path / "secret.txt").write_text("x")
    c = TestClient(main.app)
    r = c.get("/app/version.txt")
    assert (r.status_code, r.text) == (200, "19 0.19 abc\n")
    assert r.headers["cache-control"] == "no-store"  # 古い版の知らせを控えから返さない
    assert c.get("/app/mkt.apk").content == b"PK"
    assert c.get("/app/secret.txt").status_code == 404
    assert c.get("/app/..%2fsecret.txt").status_code == 404


def test_nothing_published_yet_is_404(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "APP_DIR", tmp_path / "none")
    assert TestClient(main.app).get("/app/version.txt").status_code == 404
