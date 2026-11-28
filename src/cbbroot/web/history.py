"""Each team's odds, day by day, across the season.

The site is static, so the history lives in the site itself: each build reads
the published ``data/history.json``, sets today's numbers (the last build of
an Eastern day is that day's), and publishes the file again. A copy is kept
in the cache, so a build that cannot reach the site keeps the history it
had. A build told to be strict (``CBBROOT_HISTORY_STRICT``, as the publish
workflow is) stops rather than publish a history that lost its past.

Chances are kept in hundredths of a percent, as whole numbers.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import socket
import time
import urllib.error
import urllib.request

from ..config import CACHE_DIR
from .payload import slug

METRICS = ["make_field", "win_conf_tourney", "top4_seed", "one_seed", "reach_s16",
           "reach_f4", "win_title"]
CACHE = CACHE_DIR / "history.json"


def eastern_today(now: dt.datetime | None = None) -> dt.date:
    now = now or dt.datetime.now(dt.timezone.utc)
    return (now - dt.timedelta(hours=5)).date()


def empty(year: int) -> dict:
    return {"year": year, "metrics": METRICS, "days": [], "teams": {}}


def _read(url: str, tries: int = 3):
    """The published file. A read that fails other than with a 404 is tried
    again: one slow response should not stop a build."""
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "cbbroot-build"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as err:
            if err.code == 404 or attempt == tries - 1:
                raise
        except urllib.error.URLError as err:
            if isinstance(err.reason, socket.gaierror) or attempt == tries - 1:
                raise
        except (OSError, ValueError):
            if attempt == tries - 1:
                raise
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def fetch(site: str, year: int, log=print) -> dict:
    """The published history, else the cached copy, else a new one."""
    strict = os.environ.get("CBBROOT_HISTORY_STRICT", "").strip() not in ("", "0", "false")
    try:
        hist = _read(f"{site.rstrip('/')}/data/history.json")
        if hist.get("year") == year and hist.get("metrics") == METRICS:
            return hist
        return empty(year)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            log("  no published history yet; starting one")
            return _cached(year) or empty(year)
        failure = err
    except urllib.error.URLError as err:
        if isinstance(err.reason, socket.gaierror):
            # The domain does not resolve: there is no site yet.
            log("  the site is not up yet; starting a history")
            return _cached(year) or empty(year)
        failure = err
    except (OSError, ValueError) as err:
        failure = err
    cached = _cached(year)
    if cached:
        log(f"  history from the cache ({failure})")
        return cached
    if strict:
        raise SystemExit(f"could not read the published history: {failure}")
    log(f"  no history to build on ({failure}); starting one")
    return empty(year)


def _cached(year: int) -> dict | None:
    try:
        hist = json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return hist if hist.get("year") == year and hist.get("metrics") == METRICS else None


def record(hist: dict, day: dt.date, league_rows: list[dict]) -> dict:
    """Today's numbers into the history. ``league_rows`` are each team's
    school and chances by measure."""
    key = day.isoformat()
    days = hist["days"]
    if not days or days[-1] < key:
        days.append(key)
        for series in hist["teams"].values():
            series.append(None)
    at = days.index(key)
    for r in league_rows:
        s = slug(r["team"])
        series = hist["teams"].setdefault(s, [None] * len(days))
        series[at] = [int(round(10000 * float(r["p"][m] or 0.0))) for m in METRICS]
    return hist


def record_seeds(hist: dict, day: dt.date, lines: dict[str, int], keep: int = 10) -> dict:
    """Today's projected seed line for each team in the field. Only the last
    few days are kept: the seed list only ever compares with the day before."""
    seeds = hist.setdefault("seeds", {})
    seeds[day.isoformat()] = lines
    for k in sorted(seeds)[:-keep]:
        del seeds[k]
    return hist


def seed_moves(hist: dict) -> dict:
    """Each team's move in the projected field since the last day before
    today's: lines gained (negative when it dropped), "new" for a team that
    was not in, and the teams that fell out."""
    seeds = hist.get("seeds") or {}
    days = sorted(seeds)
    if len(days) < 2:
        return {"since": None, "moves": {}, "out": []}
    now, before = seeds[days[-1]], seeds[days[-2]]
    moves = {t: (before[t] - line if t in before else "new") for t, line in now.items()}
    return {"since": days[-2], "moves": moves, "out": [t for t in before if t not in now]}


def save(hist: dict) -> None:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(hist, separators=(",", ":")), encoding="utf-8")


def team_series(hist: dict, school: str) -> dict:
    """One team's history, for its page."""
    return {"days": hist["days"], "metrics": hist["metrics"],
            "v": hist["teams"].get(slug(school), [])}


def movers(hist: dict, metric: str = "make_field", n: int = 6) -> dict:
    """The biggest changes since the day before, up and down."""
    days = hist["days"]
    if len(days) < 2:
        return {"since": None, "up": [], "down": []}
    k = hist["metrics"].index(metric)
    moves = []
    for s, series in hist["teams"].items():
        now, before = series[-1], series[-2]
        if now is None or before is None:
            continue
        d = now[k] - before[k]
        if d:
            moves.append((s, now[k], d))
    up = sorted((m for m in moves if m[2] > 0), key=lambda m: -m[2])[:n]
    down = sorted((m for m in moves if m[2] < 0), key=lambda m: m[2])[:n]
    as_dict = lambda m: {"team": m[0], "now": m[1] / 10000, "change": m[2] / 10000}
    return {"since": days[-2], "metric": metric,
            "up": [as_dict(m) for m in up], "down": [as_dict(m) for m in down]}
