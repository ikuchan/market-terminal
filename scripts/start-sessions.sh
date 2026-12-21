#!/usr/bin/env bash
# market-terminal（スマホで使うマーケット端末）の Claude Code セッションを tmux の中に立てる。
# 停電などで再起動したあとも、同じ会話の続きから立ち上がる。
#
#   bash scripts/start-sessions.sh                  # 手で試す（いつ叩いても安全）
#   systemctl --user start （unit なし。project-sessions-watch.timer が立てる）     # unit 経由
#
# ⚠ `-c`（直近の会話を続ける）は使わない。同じディレクトリに2本あると、
#   2本とも同じ会話を掴む。スロットごとに会話 ID を固定し、
#   その会話が在れば `--resume`、無ければ `--session-id` で作る。
#
# ⚠ パイプに繋がない。stdout が TTY でないと claude が print モードになる。
# ⚠ 信頼していないディレクトリでは起動直後に信頼の確認が出て止まる。
#   初回だけ、手で `cd ~/Desktop/market-terminal && claude` して信頼を通しておく。
#
# ★ この仕組みは ObsidianMemo の .backup/start-claude-sessions.sh と同じ形（SolanaColosseum の scripts/start-sessions.sh を写した）。

# ⚠ tmux の `-t` は完全一致で見つからないと**前方一致**で探す。`-t sol` は
#   sol が無いと sol2 に当たる（2026-09-09 実測）。**必ず `=` を付けて完全一致にする。**
# ⚠ ただし send-keys の宛先は**パネル**なので `=名前:`（コロン付き）。
#   `=名前` だけだと can't find pane で落ちる（同日実測）。
# ★ 2026-12-21：目標の段の CLAUDE.md（claude-common/goals/…）を --add-dir と環境変数で読ませる（本人「Bで」）。
#   外の @import は承認の画面が要るため使わない。
set -uo pipefail

CLAUDE="${CLAUDE_BIN:-$HOME/.local/bin/claude}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# 「tmux のセッション名:会話 ID:作業ディレクトリ:リモート名」
# ★ リモート名は alias に合わせる。
# ⚠ リモート画面の一覧に出るのは **セッションの表示名（custom-title）**で、
#   無いときだけ --remote-control 名にフォールバックする（2026-09-09 実測）。
#   だから `--name` も同じ値で渡す。表示名は起動時にしか付かない。
# ★ 会話 ID は 2026-12-11 に固定した（1本だけ。複数セッションは使わない想定）。
SLOTS="${SLOTS:-mkt:b0301db9-01c4-4f85-9693-c59dd65f6831:$REPO:mkt}"

log() { echo "[$(date '+%H:%M:%S')] $*"; }

command -v tmux >/dev/null 2>&1 || { log "tmux が入っていません"; exit 1; }
[ -x "$CLAUDE" ] || { log "claude が見つかりません: $CLAUDE"; exit 1; }

# そのディレクトリで claude が既に動いているか。
# ⚠ これが無いと、手で叩いたときに動いている会話を二重に立ち上げてしまう。
# その会話が既に動いているか。
# ⚠ これが無いと、手で叩いたときに動いている会話を二重に立ち上げてしまう。
# ⚠ ディレクトリで見てはいけない（2026-09-09）。同じディレクトリに2スロットあると、
#   片方が動いているだけで、もう片方まで「動いている」と判定して立てそこねる。
already_running() {
    local sid="$1" pid cl
    for pid in $(pgrep -x claude 2>/dev/null); do
        cl="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null)" || continue
        case "$cl" in *"$sid"*) return 0 ;; esac
    done
    return 1
}

while IFS= read -r entry; do
    [ -z "$entry" ] && continue
    IFS=: read -r name sid dir label <<< "$entry"
    label="${label:-$name}"   # 4欄目が無ければ tmux 名をそのまま使う

    [ -d "$dir" ] || { log "skip $name: ディレクトリが無い（$dir）"; continue; }
    if tmux has-session -t "=$name" 2>/dev/null; then
        log "skip $name: tmux セッションが既に在る"; continue
    fi
    if already_running "$sid"; then
        log "skip $name: その会話が既に動いている"; continue
    fi

    if compgen -G "$HOME/.claude/projects/*/$sid.jsonl" >/dev/null 2>&1; then
        mode="--resume $sid"; how="続きから"
    else
        mode="--session-id $sid"; how="新規"
    fi

    tmux new -d -s "$name" -c "$dir" || { log "fail $name: tmux が作れない"; continue; }
    tmux send-keys -t "=$name:" "CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD=1 $CLAUDE --remote-control ${label} --name ${label} $mode --add-dir $HOME/Desktop/claude-common/goals/earn" Enter
    log "start $name（$how／$dir）"
done <<< "$SLOTS"

log "いま在る tmux: $(tmux ls 2>/dev/null | cut -d: -f1 | tr '\n' ' ')"
