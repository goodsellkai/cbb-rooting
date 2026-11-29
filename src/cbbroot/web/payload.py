"""The JSON the site reads, built from a season and one simulation.

Three kinds of file:

  data/state.json         the season: teams, conferences, every game, the polls
  data/league.json        every team's chance at every measure
  data/team/<slug>.json   one team: its odds, its seed and record charts, what
                          each of its own games is worth, and the week's slate

Every number goes through ``clean()``: NaN becomes null, and a chance is kept
to six places, with one too small for six places kept at 1e-6 rather than
rounded to a zero that would read as never.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

import numpy as np

from ..config import METRIC_NAMES
from ..sim.engine import LeagueResults
from ..sim.leverage import SWING_METRICS, headline, swings

def slug(name: str) -> str:
    """A team's piece of the address: "Texas A&M" becomes texas-a-m."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s or "team"


def clean(obj) -> Any:
    if isinstance(obj, float):
        if not math.isfinite(obj):
            return None
        if 0 < abs(obj) < 5e-7:
            return 1e-6 if obj > 0 else -1e-6
        return round(obj, 6)
    if isinstance(obj, (np.floating,)):
        return clean(float(obj))
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return clean(obj.tolist())
    return obj


def round4(x) -> float | None:
    """A chance to the hundredth of a percentage point the site shows."""
    x = float(x)
    if not math.isfinite(x):
        return None
    return round(x, 4) if x == 0 or abs(x) >= 5e-5 else (1e-4 if x > 0 else -1e-4)


def game_row(g: dict) -> list:
    """A game in the compact form state.json keeps every game in: id, day,
    week, home, away, neutral, conference game, status, home points, away
    points, kind, home win chance, start time, TV, start time set."""
    kind = {"reg": 0, "conf_tourney": 1, "ncaa": 2}.get(g["kind"], 0)
    return [g["game_id"], g["day"], g["week"], g["home_idx"], g["away_idx"],
            int(bool(g["neutral"])), int(bool(g["conference_game"])), g["status"],
            g["home_points"], g["away_points"], kind,
            # No game is certain: a chance rounded to 1 would print as 100%.
            min(max(round(g["pwin_home"], 4), 0.0001), 0.9999)
            if g["status"] == 0 and math.isfinite(g["pwin_home"]) else None,
            g["start_date"], g.get("broadcast") or "", int(bool(g.get("time_set", True)))]


def state_payload(state, lg: LeagueResults | None, *, build: str, window: tuple,
                  bracket: dict | None = None) -> dict:
    p = state.params
    d1 = sorted(state.d1_teams, key=lambda t: t.school)
    others = {t.idx: [t.school, t.abbreviation] for t in state.teams if not t.is_d1}
    weeks = sorted({g["week"] for g in state.games} | set(window))
    return clean({
        "year": state.year, "build": build, "today": state.today.isoformat(),
        "current_week": state.current_week(), "default_week": state.default_week(),
        "window": list(window),
        "weeks": {w: [state.week_start(w).isoformat()] for w in weeks},
        "n_sims": lg.n_sims if lg else 0,
        "params": {"hca": p.hca, "sigma": p.sigma, "field_size": p.field_size,
                   "rating_sd_start": p.rating_sd_start, "margin_cap": p.margin_cap,
                   "wab_points": p.wab_points, "committee_sd": p.committee_sd,
                   "opening_auto": p.opening_auto, "opening_at_large": p.opening_at_large},
        "ratings_updated": state.ratings_updated,
        "metrics": METRIC_NAMES,
        "teams": [{"idx": t.idx, "espn": t.espn_id, "name": t.school, "full": t.name,
                   "abbr": t.abbreviation,
                   "slug": slug(t.school), "conf": t.conference, "logo": t.logo,
                   "color": t.color, "rating": round(t.rating, 2), "bpi_rank": t.bpi_rank,
                   "eligible": t.eligible} for t in d1],
        "others": others,
        "conferences": [{"name": c.name, "slug": slug(c.name), "teams": c.team_idxs,
                         "entries": list(c.fmt.entries), "hosted": list(c.fmt.hosted),
                         "estimated": c.fmt.estimated} for c in state.conferences],
        "games": [game_row(g) for g in state.games],
        "polls": {k: {str(i): r for i, r in v.items()} for k, v in state.polls.items()},
        # The real bracket once it is out: region names in playing order,
        # the 64 places (a team, or an opening-round pair), lines and bids.
        "bracket": bracket,
    })


def league_payload(lg: LeagueResults) -> dict:
    probs = lg.team_counts / max(lg.n_sims, 1)
    return clean({"metrics": lg.metric_names, "n_sims": lg.n_sims,
                  "rows": [[int(t)] + probs[j].tolist() for j, t in enumerate(lg.d1_idx)]})


def team_payload(state, lg: LeagueResults, team_idx: int, *, build: str) -> dict:
    j = lg.slot(team_idx)
    n = lg.n_sims
    head = headline(lg, j)

    # The bracket line: out, 1-16, lost in the opening round.
    lines = (lg.line_hist[j] / n).tolist()
    # The conference tournament seed, as far as the conference goes.
    conf = state.conferences[state.teams[team_idx].conf_idx]
    cseeds = (lg.cseed_hist[j][1:len(conf.team_idxs) + 1] / n).tolist()

    # Every regular-season win total the team reaches, how often, and each
    # measure's chance given it.
    wins = {}
    for w in range(lg.wins_hist.shape[1]):
        k = int(lg.wins_hist[j, w])
        if k:
            wins[w] = [k / n] + (lg.wins_metric[j, w] / k).tolist()

    own = []
    for o in lg.own_games(team_idx):
        g = o["game"]
        own.append({"id": g["game_id"], "n_win": o["n_win"], "n_loss": o["n_loss"],
                    "win": [o["win"][m] for m in METRIC_NAMES],
                    "loss": [o["loss"][m] for m in METRIC_NAMES]})

    # The week's games that move one of its measures by more than the
    # simulation's noise, and its own. The rest are kept out of the file: a
    # swing that cannot be told from noise is not a call worth making.
    sw = swings(lg, j)
    rows = []
    for gi, g in enumerate(lg.window_games):
        own_game = team_idx in (g["home_idx"], g["away_idx"])
        if not own_game and not sw["sig"][gi].any():
            continue
        rows.append({"id": g["game_id"],
                     "h": [round4(x) for x in sw["p_if_home"][gi]],
                     "a": [round4(x) for x in sw["p_if_away"][gi]],
                     "s": "".join("1" if x else "0" for x in sw["sig"][gi])})

    return clean({
        "team": state.teams[team_idx].school, "idx": team_idx, "build": build,
        "n_sims": n, "metrics": METRIC_NAMES, "headline": head,
        "expected_wins": float((np.arange(lg.wins_hist.shape[1]) * lg.wins_hist[j]).sum() / n),
        "lines": lines, "cseeds": cseeds, "wins": wins, "own": own,
        "slate": {"metrics": SWING_METRICS, "games": rows},
    })
