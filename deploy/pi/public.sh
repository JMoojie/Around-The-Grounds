#!/usr/bin/env bash
# Put the scoreboard on the public internet (optional; run once):
#   sudo ./deploy/pi/public.sh          # switch it on
#   sudo ./deploy/pi/public.sh off      # take it off the internet again
#
# Starts public_view.py (the scoreboard pages only: no setup, no sponsors) on
# this box at 127.0.0.1:8081, and shares just that with Tailscale Funnel, which
# gives it a public https://<box>.<tailnet>.ts.net address. The TV and the
# setup page are not shared. Needs Tailscale signed in on this box.
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then
    echo "Please run with sudo:  sudo ./deploy/pi/public.sh"
    exit 1
fi
APP_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
PORT="${ATG_PUBLIC_PORT:-8081}"
SERVICE=around-the-grounds-public.service

if [ "${1:-on}" = "off" ]; then
    tailscale funnel --https=443 off 2>/dev/null || tailscale funnel reset || true
    systemctl disable --now "$SERVICE" 2>/dev/null || true
    echo "The scoreboard is off the internet."
    exit 0
fi

if ! command -v tailscale >/dev/null; then
    echo "Tailscale isn't installed on this box."
    exit 1
fi

SERVICE_USER=atg
id -u "$SERVICE_USER" >/dev/null 2>&1 || SERVICE_USER="$(stat -c %U "$APP_DIR")"
cat > "/etc/systemd/system/$SERVICE" <<EOF
[Unit]
Description=Around the Grounds public view (scoreboard pages only)
After=network-online.target around-the-grounds.service
Wants=network-online.target

[Service]
User=$SERVICE_USER
WorkingDirectory=$APP_DIR
EnvironmentFile=-$APP_DIR/settings.env
Environment=ATG_PUBLIC_HOST=127.0.0.1
Environment=ATG_PUBLIC_PORT=$PORT
ExecStart=/usr/bin/python3 $APP_DIR/public_view.py
Restart=always
RestartSec=5
Nice=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now "$SERVICE"

for _ in $(seq 1 20); do
    curl -fs "http://127.0.0.1:$PORT/health" >/dev/null && break
    sleep 1
done
if ! curl -fs "http://127.0.0.1:$PORT/health" >/dev/null; then
    echo "The public view didn't start; see: journalctl -u $SERVICE"
    exit 1
fi

# If Funnel isn't allowed yet, Tailscale prints a link to allow it: open it,
# approve, then run this script again.
tailscale funnel --bg "$PORT"
echo
tailscale funnel status
echo "Anyone can now open the https address above."
