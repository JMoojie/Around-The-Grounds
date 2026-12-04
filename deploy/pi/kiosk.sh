#!/usr/bin/env bash
# Started by the kiosk service: waits for the scoreboard, then shows it full
# screen on the TV (cage is a minimal full-screen window manager).
PORT="${ATG_PORT:-8080}"
BASE="http://127.0.0.1:${PORT}"
URL="${BASE}/?tv=1"   # tv=1: this screen follows the TV remote

# Say something on the TV while the browser starts (it takes a minute or so
# on a Pi), so a dark screen doesn't look like a fault.
TTY=/dev/tty1
if [ -w "$TTY" ]; then
    setfont /usr/share/consolefonts/Uni3-TerminusBold32x16.psf.gz -C "$TTY" 2>/dev/null || true
    printf '\033[2J\033[H\033[?25l\n\n\n     Around the Grounds is starting...\n\n     The scoreboard appears in about a minute.\n' > "$TTY"
fi

for _ in $(seq 1 90); do
    curl -sf "${BASE}/health" >/dev/null && break
    sleep 2
done

# An invisible mouse cursor: cage draws one in the middle of the screen
# whenever anything that looks like a mouse is plugged in (many wireless
# keyboard receivers do), and nobody uses a mouse on the scoreboard.
# cage asks for the "default" theme whatever XCURSOR_THEME says, and draws its own
# arrow if there isn't one, so the folder has an invisible "default" theme too.
export XCURSOR_PATH="$(cd "$(dirname "$0")" && pwd)/cursor-theme"
export XCURSOR_THEME=hidden
export XCURSOR_SIZE=24

BROWSER="$(command -v chromium-browser || command -v chromium)"
cage -s -- "$BROWSER" \
    --kiosk --start-fullscreen --incognito \
    --noerrdialogs --disable-infobars --no-first-run --disable-session-crashed-bubble \
    --disable-translate --disable-features=Translate,TranslateUI \
    --disable-extensions --renderer-process-limit=1 --disk-cache-size=1048576 \
    --password-store=basic --check-for-update-interval=31536000 \
    --ozone-platform=wayland \
    "$URL"
status=$?

# The browser closed or couldn't start: say so on the TV (the service restarts it).
if [ -w "$TTY" ]; then
    printf '\033[2J\033[H\n\n\n     The scoreboard screen stopped (code %s).\n\n     Restarting it now...\n\n     If this keeps happening:  journalctl -u around-the-grounds-kiosk -n 40\n' "$status" > "$TTY"
fi
sleep 5
exit "$status"
