"""The scoreboard for the public internet: the same pages as the TV, nothing else.

    python public_view.py       # http://127.0.0.1:8081 (ATG_PUBLIC_PORT)

A separate web server from server.py, so that what is put on the internet
(for example with Tailscale Funnel) can only show the scoreboard:
  - no setup pages, uploads, remote control or extra-page sending;
  - sponsor slides only when "public_sponsors" is ticked on the setup page;
  - no score popups (and visitors never use up the TV's popups);
  - the board is built at most once every BOARD_SECONDS, however many people
    are looking, so visitors never add PlayCricket requests or load on the box.
It listens on this machine only (127.0.0.1); the tunnel brings visitors in.
"""

import os
import re
import threading
import time

from flask import Flask, abort, jsonify, make_response, send_from_directory

import config
import notice_images
import scores
import screen
import sponsor_cards

HOST = os.environ.get("ATG_PUBLIC_HOST", "127.0.0.1")
PORT = int(os.environ.get("ATG_PUBLIC_PORT", "8081"))
BOARD_SECONDS = 30
SPONSOR_FILE = re.compile(r"^[0-9a-f]{32}\.(png|jpg|gif|webp|svg)$")

app = Flask(__name__)
_cache = {"at": 0.0, "payload": None}
_lock = threading.Lock()


def _headers(response, cache="no-store"):
    response.headers["Cache-Control"] = cache
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def board_payload(now=None):
    """What /board gives the page: the scoreboard pages (sponsors if wanted, no popups)."""
    now = now or time.monotonic()
    with _lock:
        if _cache["payload"] is None or now - _cache["at"] >= BOARD_SECONDS:
            result = scores.live_board()
            if result.get("mode") == "setup":
                result = {"error": "The scoreboard isn't set up yet.", "checked": result.get("checked", "")}
            _cache.update(at=now, payload={
                "html": screen.render_board(result),
                "checked": result.get("checked", ""),
                "error": result.get("error"),
                "version": config.version(),
                "popups": [],
            })
        payload = _cache["payload"]
    return dict(payload, **_sponsors())


def _sponsors():
    """The sponsor slides, as on the TV, when they're wanted on the website."""
    settings = config.load()
    if not settings.get("public_sponsors"):
        return {"sponsors": [], "sponsor_every": 0}
    return {
        "sponsors": [{"html": sponsor_cards.card_html(s, f"/media/sponsors/{s['file']}" if s.get("file") else "")}
                     for s in settings["sponsors"]],
        "sponsor_every": settings["sponsor_every"],
        "sponsor_seconds": settings["sponsor_seconds"],
    }


@app.get("/")
def scoreboard():
    return _headers(make_response(screen.render_page()))


@app.get("/board")
def board():
    return _headers(jsonify(board_payload()))


@app.get("/media/logo")
def logo():
    name = config.get("logo")
    if not name:
        abort(404)
    return _image(send_from_directory(config.DATA_DIR, name, max_age=60))


@app.get("/media/notices/<name>")
def notice_picture(name):
    if not notice_images.FILE.match(name):
        abort(404)
    return _image(send_from_directory(notice_images.folder(), name, max_age=3600))


@app.get("/media/sponsors/<name>")
def sponsor_image(name):
    if not config.get("public_sponsors") or not SPONSOR_FILE.match(name):
        abort(404)
    return _image(send_from_directory(config.SPONSOR_DIR, name, max_age=3600))


def _image(response):
    response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    return _headers(response, response.headers.get("Cache-Control", "public, max-age=60"))


@app.get("/health")
def health():
    return "ok"


def main():
    try:
        from waitress import serve
    except ImportError:
        app.run(host=HOST, port=PORT, threaded=True)
    else:
        print(f"Around the Grounds (public view) on http://{HOST}:{PORT}")
        serve(app, host=HOST, port=PORT, threads=4)


if __name__ == "__main__":
    main()
