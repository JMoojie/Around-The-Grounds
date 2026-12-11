"""Settings.

Everything a club changes (its PlayCricket club, name, colours, logo, timings,
sponsors, setup PIN) is saved by the setup page in ``data/settings.json``.
Environment variables (on the Pi: settings.env) give the starting values and
the web server's address. The data folder is never committed to git.
"""

import copy
import json
import os
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("ATG_DATA_DIR", ROOT / "data"))
SETTINGS_FILE = DATA_DIR / "settings.json"
SPONSOR_DIR = DATA_DIR / "sponsors"


def _number(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


HOST = os.environ.get("ATG_HOST", "0.0.0.0")   # 0.0.0.0: phones on the same Wi-Fi can look too
PORT = _number("ATG_PORT", 8080)

DEFAULTS = {
    # The club (from its PlayCricket club page link; blank until set up).
    "club_id": os.environ.get("ATG_CLUB_ID", ""),
    "club_name": os.environ.get("ATG_CLUB_NAME", ""),         # e.g. "Altona Roosters Cricket Club"
    "team_prefix": os.environ.get("ATG_TEAM_PREFIX", ""),     # how PlayCricket starts team names
    "short_name": os.environ.get("ATG_SHORT_NAME", ""),       # on the scoreboard, e.g. "Roosters"
    "timezone": os.environ.get("ATG_TIMEZONE", "Australia/Melbourne"),
    # Look.
    "title": os.environ.get("ATG_TITLE", "Around the Grounds"),
    "title_note": "",                 # small text beside the heading, e.g. "* Work in progress"
    "accent": "#f2b632",
    "background": "#0b1424",
    "panel": "#13213a",
    "text": "#f4f6fb",
    "logo": "",                       # file name in the data folder
    # Pages.
    "refresh_seconds": _number("ATG_REFRESH_SECONDS", 60),
    "page_seconds": _number("ATG_PAGE_SECONDS", 20),
    "show_results": True,
    "show_leaders": True,
    "show_coming": True,
    "live_only": False,               # older boxes' setting; live_mode replaces it (see live_mode())
    # While games are being played: "break" = the live scores, then one club page (stats or a
    # notice, taking turns) after each round; "live" = only the live scores; "all" = everything
    # mixed in. "" = from live_only (ticked: "break").
    "live_mode": "",
    "show_popups": True,              # milestone pop-ups (50s, 100s, five wickets, hat-tricks)
    "show_extra": True,               # pages sent by another program (see extra_pages.py)
    "extra_key": "",                  # the key that program needs (made on the setup page)
    # Notices: [{"id", "heading", "text", "until": "YYYY-MM-DD" or ""}], each a page in the rotation.
    "notices": [],
    "notice_seconds": 5,              # how long each notice's page stays up
    # Sponsors: [{"file": ..., "name": ...}], one shown after every N pages.
    "sponsors": [],
    "sponsor_every": 3,
    "sponsor_seconds": 10,
    "public_sponsors": True,          # sponsors on the public website too (public_view.py)
    # Setup page.
    "pin_hash": "",
    # Ready-for-a-club cards (provisioning.py).
    "provisioned": "",
    "logo_pending": "",
}

_lock = threading.Lock()
_cache = {"mtime": None, "values": None}


def load():
    """The current settings (defaults, then whatever the setup page saved)."""
    with _lock:
        try:
            mtime = SETTINGS_FILE.stat().st_mtime
        except OSError:
            mtime = None
        if _cache["values"] is None or mtime != _cache["mtime"]:
            values = copy.deepcopy(DEFAULTS)
            if mtime is not None:
                try:
                    values.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
                except (OSError, ValueError):
                    pass  # a damaged file: carry on with the defaults
            _cache.update(mtime=mtime, values=values)
        # A copy, so changing a list (notices, sponsors) never changes the saved or default settings.
        return copy.deepcopy(_cache["values"])


def get(key):
    return load().get(key, DEFAULTS.get(key))


def save(**changes):
    """Save changed settings (written to a temporary file first, so a power cut can't corrupt them)."""
    unknown = set(changes) - set(DEFAULTS)
    if unknown:
        raise KeyError(f"Unknown settings: {', '.join(sorted(unknown))}")
    with _lock:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        saved = {}
        if SETTINGS_FILE.exists():
            try:
                saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            except ValueError:
                saved = {}
        saved.update(changes)
        temporary = SETTINGS_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(saved, indent=1), encoding="utf-8")
        os.replace(temporary, SETTINGS_FILE)
        _cache["values"] = None


def version():
    """Changes whenever settings are saved (the TV reloads itself when it does)."""
    try:
        return str(int(SETTINGS_FILE.stat().st_mtime * 1000))
    except OSError:
        return "0"


LIVE_MODES = ("break", "live", "all")


def live_mode():
    """What shows while games are being played (see "live_mode" above)."""
    mode = get("live_mode")
    if mode in LIVE_MODES:
        return mode
    return "break" if get("live_only") else "all"


def is_set_up():
    return bool(get("club_id"))
