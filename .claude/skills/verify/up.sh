#!/usr/bin/env bash
# 本番（8000）と別に、作業中のコードの写しを 127.0.0.1:8100 で動かす。キー無し・キャッシュは空・外への通信は 8101 の中継を通す。
#   up.sh <作業用の空のフォルダ>            写して起動（写しが済んでいれば、キャッシュを残して立て直すだけ）
#   kill $(cat <フォルダ>/proxy.pid)       通信を切る。戻すには up.sh をもう一度
#   kill $(cat <フォルダ>/server.pid <フォルダ>/proxy.pid)   片づけ
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(git -C "$HERE" rev-parse --show-toplevel)"
PY="${PY:-$REPO/.venv/bin/python}"
mkdir -p "$1/noauth"
W="$(cd "$1" && pwd)"
alive() { [ -f "$W/$1.pid" ] && kill -0 "$(cat "$W/$1.pid")" 2>/dev/null; }

if [ ! -d "$W/app" ]; then
  mkdir "$W/app"
  # git の見ているファイルだけ（.env・config.local.json・cache/ は写さない）。消したファイルは飛ばす
  (cd "$REPO" && git ls-files -z --cached --others --exclude-standard |
    while IFS= read -r -d '' f; do if [ -e "$f" ]; then printf '%s\0' "$f"; fi; done | tar --null -T - -cf -) | tar xf - -C "$W/app"
  echo '{"local_news": ["府中"]}' > "$W/app/config.local.json"  # 作り物の言葉
fi
if ! alive proxy; then
  "$PY" "$HERE/cutproxy.py" 8101 > "$W/proxy.log" 2>&1 &
  echo $! > "$W/proxy.pid"
fi
if ! alive server; then
  cd "$W/app"
  # 裏の作り直しは 10 分ごとでは待てないので 8 秒ごとに
  env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN ANTHROPIC_CONFIG_DIR="$W/noauth" \
    HTTPS_PROXY=http://127.0.0.1:8101 https_proxy=http://127.0.0.1:8101 NO_PROXY=127.0.0.1 PYTHONPATH="$W/app" \
    "$PY" -c 'import uvicorn, core.widget as w; w.PREPARE_EVERY = 8; uvicorn.run("api.main:app", host="127.0.0.1", port=8100)' \
    >> "$W/server.log" 2>&1 &
  echo $! > "$W/server.pid"
fi
for _ in $(seq 1 40); do
  alive server || { echo "起動できない"; tail -20 "$W/server.log"; exit 1; }
  curl -sf -m 30 -o /dev/null 127.0.0.1:8100/ && { echo "http://127.0.0.1:8100/  ログ: $W/server.log"; exit 0; }
  sleep 1
done
echo "40 回待っても開けない"; tail -20 "$W/server.log"; exit 1
