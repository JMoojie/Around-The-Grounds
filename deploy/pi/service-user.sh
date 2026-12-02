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
# through the folders above it (it still can't list or read anything else
# there), and read (not change) the program itself.
folder="$(dirname "$APP_DIR")"
while [ "$folder" != "/" ]; do
    chmod o+x "$folder"
    folder="$(dirname "$folder")"
done
find "$APP_DIR" \( -path "$APP_DIR/.git" -o -path "$APP_DIR/data" \) -prune -o -exec chmod o+rX {} +

# The data folder: written by the service user; readable by the owner (the
# clubroom archive copy reads the extra pages key there). New files keep the group.
mkdir -p "$APP_DIR/data"
chown -R "$SERVICE_USER:$OWNER" "$APP_DIR/data"
chmod -R u+rwX,g+rwX,o-rwx "$APP_DIR/data"
find "$APP_DIR/data" -type d -exec chmod g+s {} +
[ -f "$APP_DIR/settings.env" ] && chmod o+r "$APP_DIR/settings.env"

# Only switch over if the service user can really reach and run the program;
# otherwise the scoreboard keeps running as before (it must never go dark).
DROP_IN=/etc/systemd/system/around-the-grounds.service.d/service-user.conf
if ! runuser -u "$SERVICE_USER" -- sh -c \
        "cd '$APP_DIR' && test -r server.py && test -w data && test -r data/settings.json -o ! -e data/settings.json"; then
    echo "The $SERVICE_USER user can't reach $APP_DIR; the scoreboard stays as $OWNER for now." >&2
    if [ -f "$DROP_IN" ]; then
        rm -f "$DROP_IN"
        echo "$OWNER ALL=(root) NOPASSWD: $APP_DIR/deploy/pi/admin.sh" > /etc/sudoers.d/around-the-grounds
        chmod 440 /etc/sudoers.d/around-the-grounds
        chown -R "$OWNER:$OWNER" "$APP_DIR/data"
        systemctl daemon-reload
    fi
    exit 1
fi

# sudo: admin.sh only, for the service user (and no longer for the owner via this file).
echo "$SERVICE_USER ALL=(root) NOPASSWD: $APP_DIR/deploy/pi/admin.sh" > /etc/sudoers.d/around-the-grounds.new
chmod 440 /etc/sudoers.d/around-the-grounds.new
if visudo -cf /etc/sudoers.d/around-the-grounds.new >/dev/null; then
    mv /etc/sudoers.d/around-the-grounds.new /etc/sudoers.d/around-the-grounds
else
    rm -f /etc/sudoers.d/around-the-grounds.new
    echo "Couldn't write the sudo rule; leaving the old one." >&2
fi

mkdir -p "$(dirname "$DROP_IN")"
# Its own group, not the owner's: in the owner's group, the home folder's group
# permissions (often none) would apply instead of the pass-through above. Files
# it makes in data still get the owner's group (the folder's setgid bit).
cat > "$DROP_IN" <<EOF
[Service]
User=$SERVICE_USER
UMask=0007
EOF
systemctl daemon-reload
echo "The scoreboard's web server runs as $SERVICE_USER."
