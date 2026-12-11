# 設計（2026-12-11 に決めた初版）

## 目的
スマホ（家の外からも）で開ける、自分用のブルームバーグ風の端末。黒地に琥珀色の文字で、上にコマンド欄を置く。

## 構成
```
スマホ（PWA。ホーム画面に追加して起動）
   │  Tailscale（自分の端末だけの私設ネットワーク。インターネットには公開しない。`tailscale serve` で HTTPS）
   ▼
家の PC（Ubuntu・常時起動）
   ├ web/   : HTML と JS の1枚（ビルドなし）。黒地・琥珀色・上にコマンド欄
   │          スマホはタブ切り替え、PC は区画を並べる。ローソク足は TradingView lightweight-charts
   ├ api/   : FastAPI。コマンドを解釈して振り分ける（例 "NVDA GP"、"7203.T GP"）
   ├ core/  : Python。データ（OpenBB）・指標・バックテスト（vectorbt）
   ├ cache/ : 取得したデータのキャッシュ（git に載せない）
   └ systemd --user のサービスで常時起動（落ちたら再起動）。待ち受けは 127.0.0.1 だけ
```
画面と中身を分けるのは、あとで PC の端末向けに Textual の画面（TUI）を足しても core を使い回せるようにするため。

## コマンド（最初に入れるもの）
| コマンド | 中身 |
| --- | --- |
| `<銘柄> GP` | 日足ローソク足＋50日・200日移動平均 |
| `<銘柄> N` | ニュース（Yahoo の見出し、新しい順。http/https のリンクだけ出す。見出しは Claude Haiku で日本語にし、原文を下に小さく出す。訳は cache/ に残し同じ見出しは二度訳さない。認証が無いときは原文だけ） |
| `WEI` | 世界の主要指数（米3・日2・欧2・アジア2・ドル円・米10年債。直近2本の日足の終値で前日比。行ごとに日付が違うことがある。TOPIX 指数は Yahoo に無いので連動 ETF の 1306.T で代える） |
| `<銘柄> BT <ルール>` | バックテスト |

## バックテストの決まり
- 手数料とスリッページを合わせて片道 0.1%
- シグナルの次の足で約定（先読みしない）
- 比較の相手は10年のバイ・アンド・ホールド
- データの最後の30%はサンプル外。そこの成績を出してから数字を信じる

## データ
| 種類 | 出どころ | キー |
| --- | --- | --- |
| 株式（日本株も `7203.T`） | Yahoo Finance（OpenBB 経由） | 不要 |
| マクロ | FRED | 要（無料。`.env`） |
| ニュースの翻訳 | Claude API（`claude-haiku-5-5`） | 要（`.env` の `ANTHROPIC_API_KEY` か `ant auth login`。従量課金） |
| 開示書類 | SEC EDGAR | 不要 |
| 暗号資産 | ccxt（Binance が日本から使えなければ別の取引所） | 不要 |
| 中央銀行 | FRB・ECB・IMF | 不要 |

## 環境
- この PC の Python は 3.14。OpenBB・vectorbt の対応を見て、uv で 3.12 の venv（`.venv/`）を作る
- システムの Python には入れない
- OpenBB 5.0 は株式（`obb.equity`）と Yahoo が既定に入っていない。`openbb-equity` と `openbb-yfinance` を別に入れる（2026-12-11。依存は `pyproject.toml` と `uv.lock`、`uv sync` で再現）

## 公開リポジトリとして守ること
- API キーは `.env`（git の外）。`.env.example` だけ載せる
- ウォッチリスト・保有は `watchlist*.json` 等（git の外）
- 取得したデータ・キャッシュは載せない
- Tailscale のマシン名・家のネットワークの情報をコードや README に書かない

## 進める順番
1. uv で venv、`openbb` `vectorbt` `fastapi` `uvicorn` を入れ、`NVDA` の日足が取れるか確かめる
2. core：GP（ローソク足＋MA50/200）
3. api＋web：PC のブラウザ（127.0.0.1）で `NVDA GP` が出る
4. N・WEI
5. BT（上の決まりどおり）
6. systemd --user で常時起動
7. Tailscale（本人がインストールとログイン）→ `tailscale serve` → スマホで開く → PWA
