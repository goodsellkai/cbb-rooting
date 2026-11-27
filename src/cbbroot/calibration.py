"""Home court, game noise and BPI's error, measured.

python -m cbbroot.calibration

Home court: the average home margin in last season's conference games played
on a home floor. A conference schedule sends each team home about as often as
away, so the teams' strengths cancel and what is left is the floor.

Game noise: how far last season's results land from a rating fitted to the
whole season, with home court, counting the ratings fitted against the games.
A team's strength drifting over a season lands here too, which is right: the
simulation draws one strength per team for the rest of the season.

BPI's error about a team: how far BPI's spreads sit from the market's for
this season's games. Both miss the truth, so this is an upper bound, and it
is split evenly between the two teams in a game.
"""

from __future__ import annotations

import datetime as dt
import math
import re

import numpy as np

from .data import espn
from .data.loader import load_season, selection_sunday
from .data.season import season_start


def _home_spread(g: dict) -> float | None:
    """The closing line as points the home side is expected to win by."""
    line = g.get("line") or ""
    m = re.match(r"^([A-Z&'.\- ]+?)\s+(-?\d+(?:\.\d+)?)$", line.strip())
    if not m:
        return None if line.strip().upper() != "EVEN" else 0.0
    abbr, pts = m.group(1).strip(), float(m.group(2))
    if abbr == (g["home"].get("abbr") or ""):
        return -pts
    if abbr == (g["away"].get("abbr") or ""):
        return pts
    return None


def last_season(year: int) -> list[dict]:
    start, end = season_start(year), selection_sunday(year)
    return espn.season_games(start, end, today=dt.date.today())


def measure(year: int) -> dict:
    games = [g for g in last_season(year)
             if g["completed"] and g["season_type"] == 2 and g["kind"] != "TRNMNT"
             and g["home_points"] is not None and g["away_points"] is not None]
    conf = [g for g in games if g["conference"] and not g["neutral"]]
    home = np.array([g["home_points"] - g["away_points"] for g in conf], dtype=float)
    hca = float(home.mean())
    # Least squares over Division I games, which is every game between two
    # teams that each played at least ten.
    count = {}
    for g in games:
        for side in ("home", "away"):
            count[g[side]["id"]] = count.get(g[side]["id"], 0) + 1
    fit = [g for g in games if count[g["home"]["id"]] >= 10 and count[g["away"]["id"]] >= 10]
    ids = sorted({g[s]["id"] for g in fit for s in ("home", "away")})
    col = {t: i for i, t in enumerate(ids)}
    x = np.zeros((len(fit), len(ids)))
    y = np.zeros(len(fit))
    for r, g in enumerate(fit):
        x[r, col[g["home"]["id"]]] = 1.0
        x[r, col[g["away"]["id"]]] = -1.0
        y[r] = g["home_points"] - g["away_points"] - (0.0 if g["neutral"] else hca)
    rating, *_ = np.linalg.lstsq(x, y, rcond=None)
    resid = y - x @ rating
    dof = len(fit) - (len(ids) - 1)
    return {
        "season": year, "conference_games": int(home.size),
        "hca": hca, "hca_se": float(home.std(ddof=1) / math.sqrt(home.size)),
        "fit_games": len(fit), "teams": len(ids),
        "sigma": float(math.sqrt((resid ** 2).sum() / dof)),
    }


def bpi_error(year: int) -> dict:
    """How far BPI's spreads sit from the lines for this season's games."""
    state = load_season(year)
    p = state.params
    by_espn = {t.espn_id: t for t in state.teams}
    diffs = []
    for day in range((state.today - state.start).days + 4):
        d = state.start + dt.timedelta(days=day)
        for g in espn.games_on(d, today=state.today):
            s = _home_spread(g)
            h, a = by_espn.get(g["home"]["id"]), by_espn.get(g["away"]["id"])
            if s is None or not h or not a or not (h.is_d1 and a.is_d1):
                continue
            mu = h.rating - a.rating + (0.0 if g["neutral"] else p.hca)
            diffs.append(mu - s)
    d = np.array(diffs, dtype=float)
    sd = float(d.std(ddof=1)) if d.size > 1 else float("nan")
    return {"games": int(d.size), "spread_sd": sd, "per_team": sd / math.sqrt(2.0)}


def main() -> None:
    year = load_season().year
    past = measure(year - 1)
    print(f"Season {past['season']}: {past['conference_games']} conference games at home")
    print(f"  home court {past['hca']:.2f} points (se {past['hca_se']:.2f})")
    print(f"  {past['fit_games']} games between {past['teams']} teams: results miss a "
          f"season-long rating by {past['sigma']:.2f} points (sd)")
    now = bpi_error(year)
    print(f"Season {year}: {now['games']} games with a line so far")
    print(f"  BPI's spread sits {now['spread_sd']:.2f} points from the line (sd), "
          f"{now['per_team']:.2f} a team")


if __name__ == "__main__":
    main()
