#!/usr/bin/env bash
# The scoreboard's web server runs as its own user, "atg". That user can write
# only the data folder, can't change the program, and may use sudo for nothing
# but admin.sh (which it can't edit). So a fault in the web server can't take
# over the Pi. Safe to run again; setup.sh and update.sh run it.
#   sudo ./deploy/pi/service-user.sh && sudo systemctl restart around-the-grounds
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then
    echo "Please run with sudo:  sudo ./deploy/pi/service-user.sh"
    exit 1
fi
APP_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
OWNER="$(stat -c %U "$APP_DIR")"
SERVICE_USER=atg

if ! id -u "$SERVICE_USER" >/dev/null 2>&1; then
    useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin "$SERVICE_USER"
fi

# The program lives in the owner's home folder: let the service user pass
# through the folders above it (it still can't list or read anything else).
folder="$(dirname "$APP_DIR")"
while [ "$folder" != "/" ]; do
    chmod o+x "$folder"
    folder="$(dirname "$folder")"
done

# The data folder: written by the service user; readable by the owner (the
# clubroom archive copy reads the extra pages key there). New files keep the group.
mkdir -p "$APP_DIR/data"
chown -R "$SERVICE_USER:$OWNER" "$APP_DIR/data"
chmod -R u+rwX,g+rwX,o-rwx "$APP_DIR/data"
find "$APP_DIR/data" -type d -exec chmod g+s {} +
[ -f "$APP_DIR/settings.env" ] && chmod o+r "$APP_DIR/settings.env"

# sudo: admin.sh only, for the service user (and no longer for the owner via this file).
echo "$SERVICE_USER ALL=(root) NOPASSWD: $APP_DIR/deploy/pi/admin.sh" > /etc/sudoers.d/around-the-grounds.new
chmod 440 /etc/sudoers.d/around-the-grounds.new
if visudo -cf /etc/sudoers.d/around-the-grounds.new >/dev/null; then
    mv /etc/sudoers.d/around-the-grounds.new /etc/sudoers.d/around-the-grounds
else
    rm -f /etc/sudoers.d/around-the-grounds.new
    echo "Couldn't write the sudo rule; leaving the old one." >&2
fi

mkdir -p /etc/systemd/system/around-the-grounds.service.d
cat > /etc/systemd/system/around-the-grounds.service.d/service-user.conf <<EOF
[Service]
User=$SERVICE_USER
Group=$OWNER
UMask=0007
EOF
systemctl daemon-reload
echo "The scoreboard's web server runs as $SERVICE_USER."
