#!/usr/bin/env bash
# Started by the timer. One desk at a time; always works from the newest main.
set -euo pipefail
ROOT="${NEWS_DESK_ROOT:-$HOME/s3dat-news}"
exec 9>"$ROOT/.lock"
flock -n 9 || { echo "the desk is already running"; exit 0; }
cd "$ROOT/repo"
git rebase --abort 2>/dev/null || true
git fetch -q origin main
git reset -q --hard origin/main
git clean -fdq stories
[ -d tools/news-banner-v2/node_modules/simple-icons ] || npm ci --no-audit --no-fund --silent --prefix tools/news-banner-v2
exec python3 tools/daily-desk/desk.py "$@"
