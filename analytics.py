"""Reach: how often the scoreboard and each sponsor's slide are seen.

Two counters, each kept by the web server that sees the views:
  "tv"   (server.py)       sponsor slides and club notices shown on the clubroom TV;
  "web"  (public_view.py)  the public website: visitors, page opens, hours watched,
                           and sponsor slides and notices shown, and to how many people.
Sponsors and notices are counted one by one ("sponsor:<id>", "notice:<id>"), so a
notice for a player sponsor has its own numbers to show them.
Each day's totals are kept (data/reach-<name>.json). Visitors are told apart by a
code made from their address with a key that changes every day and is never
kept past it, so no address is stored and nobody can be followed from day to day.
Counts build up in memory and are written at most once a minute (SD cards wear).
"""

import hashlib
import json
import secrets
import threading
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

import config

FLUSH_SECONDS = 60
EVENTS_PER_VISITOR = 2000   # a day: stops one person (or a script) inflating the numbers


def _today():
    try:
        return datetime.now(ZoneInfo(config.get("timezone") or "Australia/Melbourne")).date().isoformat()
    except Exception:
        return date.today().isoformat()


class Counter:
    def __init__(self, name):
        self.path = config.DATA_DIR / f"reach-{name}.json"
        self._lock = threading.Lock()
        self._dirty = False
        self._written = 0.0
        self._data = None
        # Saved every minute in the background too, so a restart loses at most a minute.
        threading.Thread(target=self._keep_saving, daemon=True).start()

    def _keep_saving(self):
        while True:
            time.sleep(FLUSH_SECONDS)
            self.flush(force=True)

    # ------------------------------------------------------------ storage
    def _load(self):
        if self._data is None:
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._data = {}
            self._data.setdefault("days", {})
        today = _today()
        if self._data.get("today") != today:  # a new day: a new key, yesterday's visitor codes forgotten
            self._data.update(today=today, salt=secrets.token_hex(16), visitors={}, people={})
            self._dirty = True
        return self._data

    def _day(self):
        data = self._load()
        return data["days"].setdefault(data["today"], {"opens": 0, "visitors": 0, "minutes": 0.0, "shown": {}})

    def flush(self, force=False):
        with self._lock:
            if self._data is None or not self._dirty or (not force and time.monotonic() - self._written < FLUSH_SECONDS):
                return
            try:
                config.DATA_DIR.mkdir(parents=True, exist_ok=True)
                temp = self.path.with_suffix(".tmp")
                temp.write_text(json.dumps(self._data, separators=(",", ":")), encoding="utf-8")
                temp.replace(self.path)
                self._dirty, self._written = False, time.monotonic()
            except OSError:
                pass  # counting must never stop the scoreboard

    # ------------------------------------------------------------ counting
    def visitor(self, address, agent=""):
        """Today's code for a visitor (their address and browser, with today's key)."""
        with self._lock:
            salt = self._load()["salt"]
        return hashlib.sha256(f"{salt}|{address}|{agent}".encode()).hexdigest()[:20]

    def _allowed(self, who):
        """Count this visitor's event? (each visitor: at most EVENTS_PER_VISITOR a day)"""
        seen = self._data["visitors"]
        if seen.get(who, 0) >= EVENTS_PER_VISITOR:
            return False
        if who not in seen:
            self._day()["visitors"] += 1
        seen[who] = seen.get(who, 0) + 1
        return True

    def page(self, who, opened, minutes):
        """The website asked for the scoreboard: ``opened`` on the first ask, then every refresh."""
        with self._lock:
            self._load()
            if who is not None and not self._allowed(who):
                return
            day = self._day()
            day["opens"] += 1 if opened else 0
            day["minutes"] = round(day["minutes"] + minutes, 2)
            self._dirty = True
        self.flush()

    def shown(self, key, who=None):
        """A sponsor's slide or a notice was shown (``who``: the website visitor; None on the TV)."""
        with self._lock:
            self._load()
            if who is not None and not self._allowed(who):
                return
            entry = self._day()["shown"].setdefault(key, {"shown": 0, "people": 0})
            entry["shown"] += 1
            if who is not None:
                people = self._data["people"].setdefault(key, [])
                if who not in people:
                    people.append(who)
                    entry["people"] += 1
            self._dirty = True
        self.flush()

    def days(self):
        with self._lock:
            return json.loads(json.dumps(self._load()["days"]))


def read_days(name):
    """Another server's daily totals, from its file (for the setup page)."""
    try:
        return json.loads((config.DATA_DIR / f"reach-{name}.json").read_text(encoding="utf-8")).get("days", {})
    except (OSError, ValueError):
        return {}


def countable(settings):
    """[(key, label)]: every sponsor and every notice, in setup-page order."""
    items = [(f"sponsor:{s.get('id') or s.get('file', '')}", f"Sponsor: {s.get('name') or '(no name)'}")
             for s in settings.get("sponsors") or []]
    for notice in settings.get("notices") or []:
        title = str(notice.get("heading") or "").strip() or " ".join(str(notice.get("text") or "").split())[:50]
        items.append((f"notice:{notice.get('id', '')}", f"Notice: {title or '(picture only)'}"))
    return items


def summary(tv_days, web_days, settings, today=None):
    """Totals for the last 7 and 30 days and all time: the website, and each sponsor and notice on both."""
    today = date.fromisoformat(today or _today())
    periods = (("Last 7 days", 7), ("Last 30 days", 30), ("All time", None))

    def within(day, span):
        return span is None or (today - date.fromisoformat(day)).days < span

    website = []
    for label, span in periods:
        days = [v for d, v in web_days.items() if within(d, span)]
        website.append({"period": label, "visitors": sum(v.get("visitors", 0) for v in days),
                        "opens": sum(v.get("opens", 0) for v in days),
                        "hours": round(sum(v.get("minutes", 0) for v in days) / 60, 1)})
    rows = []
    for key, name in countable(settings):
        row = {"name": name, "periods": []}
        for label, span in periods:
            def total(days, field):
                return sum((v.get("shown", {}).get(key) or {}).get(field, 0)
                           for d, v in days.items() if within(d, span))
            row["periods"].append({"period": label, "tv": total(tv_days, "shown"), "web": total(web_days, "shown"),
                                   "people": total(web_days, "people")})
        rows.append(row)
    return {"website": website, "items": rows, "since": min(list(tv_days) + list(web_days), default="")}


def csv_text(tv_days, web_days, settings):
    """One row a day: the website's numbers, then each sponsor and notice on the TV and website."""
    import csv
    import io

    names = countable(settings)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Date", "Website visitors", "Website opens", "Website hours watched"]
                    + [f"{name} - {where}" for _, name in names
                       for where in ("shown on TV", "shown on website", "website people")])
    for day in sorted(set(tv_days) | set(web_days)):
        web, tv = web_days.get(day, {}), tv_days.get(day, {})
        row = [day, web.get("visitors", 0), web.get("opens", 0), round(web.get("minutes", 0) / 60, 2)]
        for key, _ in names:
            t, w = tv.get("shown", {}).get(key) or {}, web.get("shown", {}).get(key) or {}
            row += [t.get("shown", 0), w.get("shown", 0), w.get("people", 0)]
        writer.writerow(row)
    return out.getvalue()
