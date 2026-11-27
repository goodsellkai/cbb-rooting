"""A made-up season for tests: conferences of teams with ratings, a full
schedule, the first part of it played. It goes through ``build_season`` like
the real one, so everything downstream is exercised without the network.
"""

from __future__ import annotations

import datetime as dt

import numpy as np

from ..config import ModelParams
from .season import build_season, season_start

NAMES = ["SEC", "Big Ten", "ACC", "Big East", "Atlantic 10", "WCC", "MAC", "Ivy League"]


def small_params() -> ModelParams:
    """A field that fits a small league: 32 teams, two opening-round games
    of each kind."""
    return ModelParams(field_size=32, opening_auto=4, opening_at_large=4, bubble_rank=30)


def synthetic_season(n_conf: int = 8, per_conf: int = 10, played_days: int = 40,
                     seed: int = 7, year: int = 2027) -> object:
    rng = np.random.default_rng(seed)
    start = season_start(year)
    confs, bpi, teams = [], {"teams": {}}, []
    tid = 1000
    for c in range(n_conf):
        members = []
        level = 8.0 - 3.0 * c
        for k in range(per_conf):
            tid += 1
            name = f"T{c}{k:02d}"
            members.append({"id": str(tid), "school": name, "name": name + " U",
                            "abbr": name, "logo": ""})
            bpi["teams"][str(tid)] = {"bpi": float(level + rng.normal(0, 5)), "offense": 0.0,
                                      "defense": 0.0, "rank": tid - 1000, "logo": "",
                                      "color": "336699", "alt_color": "ffffff"}
        confs.append({"id": str(c), "name": NAMES[c % len(NAMES)] + (f" {c}" if c >= len(NAMES) else ""),
                      "teams": members})
        teams.append(members)

    games, gid = [], 1

    def add(day, h, a, conf):
        nonlocal gid
        gid += 1
        date = start + dt.timedelta(days=day)
        played = day < played_days
        rh, ra = bpi["teams"][h["id"]]["bpi"], bpi["teams"][a["id"]]["bpi"]
        m = rh - ra + 2.5 + rng.normal(0, 10.9)
        hp = int(70 + max(m, 0) // 1) if played else None
        ap = int(70 + max(-m, 0) // 1) if played else None
        if played and hp == ap:
            hp += 1
        side = lambda t: {"id": t["id"], "school": t["school"], "name": t["name"],
                          "abbr": t["abbr"], "logo": "", "color": "336699", "conference_id": None}
        games.append({"id": str(gid), "date": f"{date.isoformat()}T23:00Z", "season_type": 2,
                      "kind": "STD", "home": side(h), "away": side(a),
                      "home_points": hp, "away_points": ap, "completed": played,
                      "state": "post" if played else "pre", "neutral": False,
                      "conference": conf, "note": "", "broadcast": "", "time_set": True,
                      "spread": None, "line": None, "home_seed": None, "away_seed": None})

    # Non-conference games in the first weeks, conference play after.
    day = 0
    for r in range(8):
        for c in range(n_conf):
            o = (c + r + 1) % n_conf
            if o == c:
                continue
            for k in range(per_conf):
                if (c + k + r) % 2 == 0:
                    add(day + (k % 5), teams[c][k], teams[o][(k + r) % per_conf], False)
        day += 4
    day = max(day, 36)
    for c in range(n_conf):
        m = teams[c]
        for i in range(per_conf):
            for j in range(i + 1, per_conf):
                d = day + 2 * ((i + j) % 30)
                add(d, m[i], m[j], True)
                add(d + 40, m[j], m[i], True)
    return build_season(year, confs, games, bpi, today=start + dt.timedelta(days=played_days),
                        params=small_params())
