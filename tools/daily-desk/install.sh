#!/usr/bin/env bash
# Installs or updates the desk's units on the server (user units; needs `loginctl enable-linger`).
set -euo pipefail
units="$HOME/.config/systemd/user"; mkdir -p "$units"
cat > "$units/s3dat-news-desk.service" <<'U'
[Unit]
Description=S3DAT News desk: publish finished pieces
[Service]
Type=oneshot
ExecStart=%h/s3dat-news/repo/tools/daily-desk/run.sh
TimeoutStartSec=3h
Nice=10
MemoryMax=3G
U
cat > "$units/s3dat-news-desk.timer" <<'U'
[Unit]
Description=S3DAT News desk every 15 minutes, 06:00 to 21:45 UTC
[Timer]
OnCalendar=*-*-* 06..21:00/15:00 UTC
Persistent=true
[Install]
WantedBy=timers.target
U
cat > "$units/s3dat-news-check.service" <<'U'
[Unit]
Description=S3DAT News rule checker on 127.0.0.1:8791
[Service]
ExecStart=/usr/bin/python3 %h/s3dat-news/repo/tools/daily-desk/checkd.py
Restart=always
RestartSec=5
MemoryMax=1G
NoNewPrivileges=true
[Install]
WantedBy=default.target
U
systemctl --user daemon-reload
systemctl --user enable --now s3dat-news-desk.timer s3dat-news-check.service
systemctl --user restart s3dat-news-check.service
systemctl --user list-timers s3dat-news-desk.timer --no-pager
