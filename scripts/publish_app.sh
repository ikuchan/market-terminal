#!/usr/bin/env bash
# スマホのアプリの新しい版を置き場（data/app。git に載せない）に出す。スマホは、次に端末の画面を開いたとき自分で入れ替わる。
# 先に versionCode と versionName を上げ、cd android && gradle --offline :app:assembleDebug を済ませておく。ANDROID_HOME が要る。
set -euo pipefail
cd "$(dirname "$0")/.."
apk=android/app/build/outputs/apk/debug/app-debug.apk; dir=data/app; mkdir -p "$dir"
grep -qE '^terminal\.url=https://' android/local.properties || { echo "android/local.properties に terminal.url が無い（つながらないアプリになる）"; exit 1; }
tool=$(printf '%s\n' "$ANDROID_HOME"/build-tools/*/aapt2 | sort -V | tail -1)
info=$("$tool" dump badging "$apk" | sed -n 1p)
code=$(sed -E "s/.*versionCode='([0-9]+)'.*/\1/" <<<"$info"); name=$(sed -E "s/.*versionName='([^']+)'.*/\1/" <<<"$info")
old=$(cut -d' ' -f1 "$dir/version.txt" 2>/dev/null || echo 0)
[ "$code" -gt "$old" ] || { echo "番号 $code は、出してある $old より新しくない（スマホは入れ替わらない）"; exit 1; }
cp "$apk" "$dir/.new"; sha=$(sha256sum "$dir/.new" | cut -d' ' -f1)
mv "$dir/.new" "$dir/mkt.apk"  # APK が先、知らせが後。途中で見られても、中身が合わずに入らないだけ
printf '%s %s %s\n' "$code" "$name" "$sha" > "$dir/.new"; mv "$dir/.new" "$dir/version.txt"
# 本番のサーバーから、出したものがそのまま取れるか
[ "$(curl -sf 127.0.0.1:8000/app/mkt.apk | sha256sum | cut -d' ' -f1)" = "$sha" ] || { echo "本番のサーバーから取れない（立て直したか）"; exit 1; }
echo "出した：$(curl -sf 127.0.0.1:8000/app/version.txt)"
