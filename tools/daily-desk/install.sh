#!/usr/bin/env bash
# Installs or updates the desk's timer on the server (user units; needs `loginctl enable-linger`).
set -euo pipefail
units="$HOME/.config/systemd/user"; mkdir -p "$units"
cat > "$units/s3dat-news-desk.service" <<'U'
[Unit]
Description=S3DAT News daily desk (at most one piece a day)
[Service]
Type=oneshot
ExecStart=%h/s3dat-news/repo/tools/daily-desk/run.sh
TimeoutStartSec=3h
Nice=10
MemoryMax=3G
U
cat > "$units/s3dat-news-desk.timer" <<'U'
[Unit]
Description=S3DAT News daily desk: 06:00 UTC, with retries that do nothing once the piece is out
[Timer]
OnCalendar=*-*-* 06,08,11,15:00:00 UTC
Persistent=true
[Install]
WantedBy=timers.target
U
systemctl --user daemon-reload
systemctl --user enable --now s3dat-news-desk.timer
systemctl --user list-timers s3dat-news-desk.timer --no-pager
