"""The scoreboard for the public internet: the same pages as the TV, nothing else.

    python public_view.py       # http://127.0.0.1:8081 (ATG_PUBLIC_PORT)

A separate web server from server.py, so that what is put on the internet
(for example with Tailscale Funnel) can only show the scoreboard:
  - no setup pages, uploads, remote control or extra-page sending;
  - sponsor slides only when "public_sponsors" is ticked on the setup page;
  - no score popups (and visitors never use up the TV's popups);
  - visitors, hours watched, and sponsor slides and notices seen are counted
    for the setup page's Reach section (analytics.py; no addresses kept);
  - the board is built at most once every BOARD_SECONDS, however many people
    are looking, so visitors never add PlayCricket requests or load on the box.
It listens on this machine only (127.0.0.1); the tunnel brings visitors in.
"""

import atexit
import os
import re
import threading
import time

from flask import Flask, abort, jsonify, make_response, request, send_from_directory

import analytics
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
REACH = analytics.Counter("web")
atexit.register(REACH.flush, True)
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
    # The settings' version as it is now (not as cached), so open pages don't reload over and over.
    return dict(payload, version=config.version(), **_sponsors())


def _sponsors():
    """The sponsor slides, as on the TV, when they're wanted on the website."""
    settings = config.load()
    if not settings.get("public_sponsors"):
        return {"sponsors": [], "sponsor_every": 0}
    return {
        "sponsors": [{"id": s.get("id") or s.get("file", ""),
                      "html": sponsor_cards.card_html(s, f"/media/sponsors/{s['file']}" if s.get("file") else "")}
                     for s in settings["sponsors"]],
        "sponsor_every": settings["sponsor_every"],
        "sponsor_seconds": settings["sponsor_seconds"],
    }


@app.get("/")
def scoreboard():
    return _headers(make_response(screen.render_page()))


@app.get("/board")
def board():
    payload = board_payload()
    # The page asks once when it opens (?open=1), then every refresh_seconds while it's open.
    opened = request.args.get("open") == "1"
    REACH.page(_visitor(), opened, 0 if opened else config.get("refresh_seconds") / 60)
    return _headers(jsonify(payload))


@app.post("/seen")
def seen():
    """A sponsor's slide or a club notice was shown to this visitor."""
    data = request.get_json(silent=True) or {}
    item = str(data.get("item") or "")
    settings = config.load()
    if item.startswith("sponsor:") and not settings.get("public_sponsors"):
        item = ""
    if item and item in dict(analytics.countable(settings)):
        REACH.shown(item, _visitor())
    return ("", 204)


def _visitor():
    """Today's code for whoever is asking. The tunnel (on this box) passes their
    address on in X-Forwarded-For; it's turned into a code, never kept."""
    address = request.remote_addr or ""
    if address in ("127.0.0.1", "::1"):
        address = request.headers.get("X-Forwarded-For", address).split(",")[0].strip()
    return REACH.visitor(address, request.headers.get("User-Agent", ""))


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
