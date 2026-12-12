# market-terminal

黒地に琥珀色の文字で動く、自分用のマーケット端末。スマホのブラウザから使う。
`NVDA GP` のようなコマンドで、日足のローソク足と50日・200日の移動平均線を出す。バックテストも付ける。

- データは無料の公開ソース（Yahoo Finance・FRED・SEC EDGAR・各国の中央銀行）を [OpenBB](https://github.com/OpenBB-finance/OpenBB) 経由で取る。Yahoo の株価は15〜20分遅れ
- 投資の助言ではない。表示とバックテストの道具

設計は [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## 動かす
```
uv sync
.venv/bin/uvicorn api.main:app --host 127.0.0.1 --port 8000
```
常時起動は systemd --user（`deploy/market-terminal.service` の先頭に入れ方）。コードを変えたら `systemctl --user restart market-terminal`。
ブラウザで http://127.0.0.1:8000/ を開くと、主要な銘柄のニュース（`N`）が出る。上の欄に `NVDA GP`（チャート）、`NVDA N`（ニュース）、`NVDA BT SMA 50 200`（バックテスト）、`WEI`（世界の主要指数）と打つ。名前でも探せる（`トヨタ`、`ソラナ`、`暗号資産`、`日本国債 10年`）（`/` で欄に移る、↑↓で履歴）。`?q=7203.T%20GP` を付けて開くとそのまま出る。Android のウィジェットは `android/`（`/api/widget` を読む小さなアプリ）。ビルドは JDK 21 と Android SDK（compileSdk 36）・Gradle を用意し、`android/local.properties` に `sdk.dir=…` と `terminal.url=https://<この PC の Tailscale の名前>/` を書いてから、`android/` で `gradle :core:test :app:assembleDebug`。できた `app/build/outputs/apk/debug/app-debug.apk` をスマホに入れる。

チャートは [TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts) 5.4.0（Apache-2.0、`web/vendor/` に同梱）。
