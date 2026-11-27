"""Work out each conference tournament's format from last season's results.

The formats are not published anywhere in one place, but every tournament
game is on ESPN's scoreboard, labelled. A single-elimination bracket can be
rebuilt from the games alone: the final is the last game, the games before it
are the ones its two teams played, and so on back. A team's entry round is the
depth of its first game, and how many teams enter in each round is the format.

python tools/formats.py 2026
"""

from __future__ import annotations

import collections
import datetime as dt
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

SCOREBOARD = ("https://site.api.espn.com/apis/site/v2/sports/basketball/"
              "mens-college-basketball/scoreboard?groups=50&limit=500&dates={day}")
GROUPS = ("https://site.api.espn.com/apis/site/v2/sports/basketball/"
          "mens-college-basketball/groups")
HEADERS = {"User-Agent": "curl/8.9.1"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=30) as r:
        return json.load(r)


def days(start, end):
    d = start
    while d <= end:
        yield d.strftime("%Y%m%d")
        d += dt.timedelta(days=1)


def tournament_games(year):
    """Every conference tournament game of the season ending in ``year``."""
    out = []
    span = list(days(dt.date(year, 2, 24), dt.date(year, 3, 16)))
    with ThreadPoolExecutor(8) as pool:
        for board in pool.map(lambda d: get(SCOREBOARD.format(day=d)), span):
            for e in board.get("events", []):
                c = e["competitions"][0]
                if c.get("type", {}).get("abbreviation") != "TRNMNT" or e["season"]["type"] != 2:
                    continue
                if c["status"]["type"].get("completed") is not True:
                    continue
                sides = {x["homeAway"]: x for x in c["competitors"]}
                h, a = sides["home"], sides["away"]
                won = h if h.get("winner") else a
                lost = a if won is h else h
                out.append({
                    "date": e["date"], "note": (c.get("notes") or [{}])[0].get("headline", ""),
                    "winner": won["team"]["id"], "loser": lost["team"]["id"],
                    "home": h["team"]["id"], "neutral": bool(c.get("neutralSite")),
                    "conf": h["team"].get("conferenceId") or a["team"].get("conferenceId"),
                    "names": {h["team"]["id"]: h["team"]["shortDisplayName"],
                              a["team"]["id"]: a["team"]["shortDisplayName"]},
                })
    return out


def bracket(games):
    """Entry round of every team, counted back from the final (round 0)."""
    games = sorted(games, key=lambda g: g["date"])
    final = games[-1]
    depth = {id(final): 0}
    by_team = collections.defaultdict(list)
    for g in games:
        by_team[g["winner"]].append(g)
        by_team[g["loser"]].append(g)
    queue = [final]
    while queue:
        g = queue.pop()
        for t in (g["winner"], g["loser"]):
            before = [x for x in by_team[t] if x["date"] < g["date"]]
            if before:
                prev = before[-1]
                if id(prev) not in depth:
                    depth[id(prev)] = depth[id(g)] + 1
                    queue.append(prev)
    entry = {}
    for t, gs in by_team.items():
        first = min(gs, key=lambda x: x["date"])
        entry[t] = depth.get(id(first))
    rounds = max(v for v in entry.values() if v is not None) + 1
    counts = collections.Counter(rounds - 1 - v for v in entry.values() if v is not None)
    # Rounds played at a team's own gym, counted from the first.
    hosted = sorted({rounds - 1 - depth[id(g)] for g in games
                     if id(g) in depth and not g["neutral"]})
    return [counts.get(r, 0) for r in range(rounds)], hosted, len(games), len(entry)


def main(year):
    groups = get(GROUPS)["groups"][0]["children"]
    names = {}
    for c in groups:
        # The conference id on a team is not in this list; the team ids are.
        for t in c.get("teams", []):
            names[t["id"]] = c["name"]
    games = tournament_games(year)
    by_conf = collections.defaultdict(list)
    for g in games:
        # Grouped by the tournament's own name: a team's conference now can be
        # a different one from the one it played that tournament in.
        by_conf[g["note"].split(" - ")[0]].append(g)
    result = {}
    for conf, gs in sorted(by_conf.items()):
        entries, hosted, n_games, n_teams = bracket(gs)
        ok = n_games == n_teams - 1
        members = collections.Counter(names.get(t) for g in gs for t in (g["winner"], g["loser"]))
        now = members.most_common(1)[0][0]
        result[conf] = {"entries": entries, "hosted_rounds": hosted, "teams": n_teams,
                        "conference_now": now, "single_elimination": ok}
        print(f"{conf:40s} teams {n_teams:2d} entries {entries} hosted {hosted} "
              f"{'' if ok else 'NOT single elimination'}  (most teams now in {result[conf]['conference_now']})")
    json.dump(result, open(f"formats_{year}.json", "w"), indent=1)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2026)
