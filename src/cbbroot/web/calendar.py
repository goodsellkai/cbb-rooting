"""A calendar a fan can subscribe to: a team's own games, and the other games
worth rooting for, each saying which side to root for and what it is worth.

Written for every team at each build, as ``team/<slug>/calendar.ics``.
Calendar apps fetch it again on their own, so the rooting picks stay as
current as the site.
"""

from __future__ import annotations

import datetime as dt

from .pages import SITE_NAME, SITE_URL
from .payload import slug

# The measures a team's calendar can be about, in the order a fan's race
# runs: the first one it has a real chance at, but not a sure one.
RACE = ["make_field", "top4_seed", "one_seed", "reach_s16", "reach_f4", "win_title"]
LABEL = {"make_field": "NCAA tournament odds", "top4_seed": "top-4 seed odds",
         "one_seed": "1 seed odds", "reach_s16": "Sweet 16 odds", "reach_f4": "Final Four odds",
         "win_title": "title odds", "win_conf_tourney": "conference tournament odds"}
MIN_SWING = 0.005          # a game worth less than half a point is left out
PER_DAY = 2                # other games a day, at most


def race_of(headline: dict) -> str:
    for m in RACE:
        p = headline[m]["p"]
        if 0.02 < p < 0.97:
            return m
    return "win_title" if headline["make_field"]["p"] >= 0.97 else "win_conf_tourney"


def _esc(s: str) -> str:
    return (s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\n", "\\n"))


def _fold(line: str) -> str:
    """Lines over 75 octets continue on the next, indented, as RFC 5545 asks."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > 74:
            out.append(cur)
            cur = " " + ch
        else:
            cur += ch
    out.append(cur)
    return "\r\n".join(out)


def _stamp(iso: str) -> str | None:
    try:
        t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return t.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def team_calendar(state, team, payload, now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now(dt.timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    games = {g["game_id"]: g for g in state.games}
    by = {t.idx: t for t in state.teams}
    m = race_of(payload["headline"])
    words = LABEL.get(m, "odds")
    mi = payload["metrics"].index(m)
    url = f"{SITE_URL}/team/{slug(team.school)}/"
    events = []

    def event(g, summary, desc):
        start = _stamp(g.get("start_date") or "")
        if not start:
            return
        events.append("\r\n".join(_fold(x) for x in [
            "BEGIN:VEVENT", f"UID:{g['game_id']}-{slug(team.school)}@{SITE_URL.split('//')[-1]}",
            f"DTSTAMP:{stamp}", f"DTSTART:{start}", "DURATION:PT2H",
            f"SUMMARY:{_esc(summary)}", f"DESCRIPTION:{_esc(desc)}", f"URL:{url}",
            "END:VEVENT"]))

    # Its own games, with what each result does.
    for o in payload.get("own") or []:
        g = games.get(o["id"])
        if not g or g["status"] != 0:
            continue
        home = g["home_idx"] == team.idx
        opp = by[g["away_idx"] if home else g["home_idx"]]
        where = "vs" if home or g["neutral"] else "at"
        ph = g["pwin_home"]
        chance = ph if home else (1 - ph if ph == ph else ph)
        win, loss = o["win"][mi], o["loss"][mi]
        desc = ""
        if chance == chance and chance is not None:
            desc += f"{team.school} wins {100 * chance:.0f}% of the time. "
        if win is not None and loss is not None:
            desc += (f"A win takes its {words} to {100 * win:.2f}%, a loss to "
                     f"{100 * loss:.2f}%. ")
        event(g, f"{team.school} {where} {opp.school}", desc + url)

    # The other games, the ones worth the most each day.
    slate = payload.get("slate") or {}
    k = (slate.get("metrics") or []).index(m) if m in (slate.get("metrics") or []) else -1
    by_day: dict[str, list] = {}
    for r in slate.get("games") or []:
        g = games.get(r["id"])
        if not g or g["status"] != 0 or team.idx in (g["home_idx"], g["away_idx"]) or k < 0:
            continue
        h, a = r["h"][k], r["a"][k]
        if h is None or a is None or r["s"][k] != "1" or abs(h - a) < MIN_SWING:
            continue
        by_day.setdefault(g["day"], []).append((abs(h - a), g, h, a))
    for day in sorted(by_day):
        for d, g, h, a in sorted(by_day[day], key=lambda x: -x[0])[:PER_DAY]:
            root, other = ((by[g["home_idx"]], by[g["away_idx"]]) if h > a
                           else (by[g["away_idx"]], by[g["home_idx"]]))
            hi, lo = max(h, a), min(h, a)
            event(g, f"Root for {root.school} over {other.school}",
                  f"For {team.school}: its {words} are {100 * hi:.2f}% if {root.school} wins "
                  f"and {100 * lo:.2f}% if not. {url}")

    head = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:-//{SITE_NAME}//rooting guide//EN",
            "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
            _fold(f"X-WR-CALNAME:{_esc(team.school)} on {SITE_NAME}"),
            _fold(f"X-WR-CALDESC:{_esc(team.school)}'s games and the games to root for")
            , "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    return "\r\n".join(head + events + ["END:VCALENDAR"]) + "\r\n"
