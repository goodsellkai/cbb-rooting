"""Everything the site needs from ESPN's public APIs: the games day by day,
the conferences and their teams, BPI and the polls.

The site API refuses browser-like user agents and accepts plain ones; the
power index wants the opposite. Neither is metered, and every response is
cached on disk, so a build after the first reads mostly from the cache.
"""

from __future__ import annotations

import datetime as dt
import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import cache

BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball"
SCOREBOARD = BASE + "/scoreboard?groups=50&limit=500&dates={day}"
STANDINGS = ("https://site.api.espn.com/apis/v2/sports/basketball/mens-college-basketball"
             "/standings?season={year}&level=3")
POWERINDEX = ("https://site.web.api.espn.com/apis/fitt/v3/sports/basketball/"
              "mens-college-basketball/powerindex?region=us&lang=en&contentorigin=espn"
              "&season={year}&limit=100&page={page}")
RANKINGS = BASE + "/rankings?season={year}"

_PLAIN = {"User-Agent": "curl/8.9.1"}
_BROWSER = {"User-Agent": "Mozilla/5.0 (compatible; cbbroot/0.1)"}

# How long a day's games are kept before asking again. A day that is over
# does not change; today's does, and a day ahead can still be rescheduled.
TTL_FINISHED = 30 * 86400
TTL_TODAY = 10 * 60
TTL_AHEAD = 12 * 3600


class ESPNError(RuntimeError):
    pass


def _get(url: str, headers=_PLAIN) -> dict:
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        raise ESPNError(f"ESPN request failed: {url}: {exc}") from exc


def eastern_day(stamp: str) -> dt.date:
    """The calendar day a game is played on, in Eastern time, which is how
    the sport keeps its schedule. Games run November to March, all of it
    standard time."""
    t = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return (t - dt.timedelta(hours=5)).date()


def _game(e: dict) -> dict | None:
    c = e["competitions"][0]
    sides = {x.get("homeAway"): x for x in c.get("competitors", [])}
    h, a = sides.get("home"), sides.get("away")
    if not h or not a:
        return None

    def team(x):
        t = x["team"]
        return {"id": str(t.get("id")), "school": t.get("shortDisplayName") or t.get("location"),
                "name": t.get("displayName"), "abbr": t.get("abbreviation"),
                "logo": t.get("logo"), "color": t.get("color"),
                "conference_id": t.get("conferenceId")}

    status = c.get("status", {}).get("type", {})
    note = ""
    for n in c.get("notes") or []:
        note = n.get("headline") or note
    odds = (c.get("odds") or [{}])[0]
    bcast = ""
    for b in c.get("broadcasts") or []:
        names = b.get("names") or []
        if names:
            bcast = names[0]
            break

    def points(x):
        try:
            return int(x.get("score"))
        except (TypeError, ValueError):
            return None

    return {
        "id": str(e.get("id")), "date": e.get("date"),
        "season_type": e.get("season", {}).get("type"),
        "kind": c.get("type", {}).get("abbreviation", "STD"),
        "home": team(h), "away": team(a),
        "home_points": points(h), "away_points": points(a),
        "completed": bool(status.get("completed")),
        "state": status.get("state", "pre"),
        "neutral": bool(c.get("neutralSite")),
        "conference": bool(c.get("conferenceCompetition")),
        "note": note, "broadcast": bcast,
        "time_set": not bool(c.get("timeValid") is False),
        "spread": odds.get("spread"), "line": odds.get("details"),
        "home_seed": (h.get("curatedRank") or {}).get("current"),
        "away_seed": (a.get("curatedRank") or {}).get("current"),
    }


def games_on(day: dt.date, *, today: dt.date, force: bool = False) -> list[dict]:
    """Every Division I game played on ``day``."""
    key = {"day": day.isoformat()}
    # A day is only kept for good once it was fetched after it was over. A
    # copy fetched while the day was still ahead holds games not yet played.
    age = cache.cache_age("cbb_scoreboard", key)
    settled = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(12),
                                  tzinfo=dt.timezone.utc).timestamp()
    fetched_after = age is not None and time.time() - age >= settled
    if day < today - dt.timedelta(days=1) and (age is None or fetched_after):
        ttl = TTL_FINISHED
    elif day <= today:
        ttl = TTL_TODAY
    else:
        ttl = TTL_AHEAD

    def go():
        board = _get(SCOREBOARD.format(day=day.strftime("%Y%m%d")))
        out = []
        for e in board.get("events", []):
            g = _game(e)
            if g is not None:
                out.append(g)
        return out

    return cache.get_or_fetch("cbb_scoreboard", key, ttl, go, force=force)


def season_games(start: dt.date, end: dt.date, *, today: dt.date | None = None,
                 force: bool = False) -> list[dict]:
    """Every game from ``start`` to ``end``, a day at a time, since the
    scoreboard refuses ranges."""
    today = today or dt.date.today()
    days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    with ThreadPoolExecutor(8) as pool:
        boards = list(pool.map(lambda d: games_on(d, today=today, force=force), days))
    seen, out = set(), []
    for board in boards:
        for g in board:
            if g["id"] not in seen:
                seen.add(g["id"])
                out.append(g)
    return out


def conferences(year: int, *, force: bool = False) -> list[dict]:
    """The Division I conferences and their teams, from the standings."""
    def go():
        d = _get(STANDINGS.format(year=year))
        out = []
        for c in d.get("children", []):
            teams = []
            for entry in c.get("standings", {}).get("entries", []):
                t = entry["team"]
                logos = t.get("logos") or []
                teams.append({"id": str(t["id"]), "school": t.get("shortDisplayName"),
                              "name": t.get("displayName"), "abbr": t.get("abbreviation"),
                              "location": t.get("location"),
                              "logo": logos[0]["href"] if logos else None})
            out.append({"id": str(c.get("id")), "name": c.get("name"),
                        "abbr": c.get("abbreviation"), "teams": teams})
        return out
    return cache.get_or_fetch("cbb_standings", {"year": year}, 6 * 3600, go, force=force)


def bpi(year: int, *, force: bool = False) -> dict:
    """ESPN's Basketball Power Index, by team id: points better than an
    average Division I team on a neutral floor, and its offense and defense."""
    def go():
        out = {}
        page = 1
        while True:
            d = _get(POWERINDEX.format(year=year, page=page), _BROWSER)
            names = []
            for cat in d.get("categories", []):
                if cat.get("name") == "bpi":
                    names = cat.get("names") or []
            for row in d.get("teams", []):
                t = row["team"]
                vals = {}
                for cat in row.get("categories", []):
                    if cat.get("name") == "bpi":
                        for n, v in zip(names, cat.get("values") or []):
                            vals[n] = v
                if "bpi" in vals:
                    out[str(t["id"])] = {
                        "bpi": float(vals["bpi"]),
                        "offense": float(vals.get("bpioffense", 0.0)),
                        "defense": float(vals.get("bpidefense", 0.0)),
                        "rank": int(vals.get("bpirank", 0) or 0),
                        "logo": next((lg["href"] for lg in t.get("logos", [])
                                      if "default" in lg.get("rel", [])), None),
                        "color": t.get("color"), "alt_color": t.get("alternateColor"),
                    }
            pages = (d.get("pagination") or {}).get("pages", 1)
            if page >= pages:
                break
            page += 1
        return {"teams": out, "updated": d.get("lastUpdated")}
    return cache.get_or_fetch("cbb_bpi", {"year": year}, 3 * 3600, go, force=force)


def polls(year: int, *, force: bool = False) -> dict:
    """The AP and coaches' polls this week, by team id."""
    def go():
        d = _get(RANKINGS.format(year=year))
        out = {}
        for r in d.get("rankings", []):
            kind = {"ap": "ap", "usa": "coaches"}.get(r.get("type"))
            if not kind:
                continue
            out[kind] = {"week": (r.get("occurrence") or {}).get("number"),
                         "label": r.get("headline", ""),
                         "ranks": {str(x["team"]["id"]): int(x["current"])
                                   for x in r.get("ranks", []) if x.get("current")}}
        return out
    return cache.get_or_fetch("cbb_polls", {"year": year}, 3 * 3600, go, force=force)
