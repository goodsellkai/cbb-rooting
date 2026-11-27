"""The committee model against the fields the real committee picked.

python -m cbbroot.backtest

For each past season, every game up to Selection Sunday is rated the way a
simulated season is (a capped margin rating and wins above bubble), the
automatic bids go to the real conference champions, and the model picks the
at-large teams and seeds the field. It is scored on how many at-large teams
it gets right and how far its seed lines sit from the real ones, over a grid
of the two settings that matter: how much a win above bubble is worth in
rating points, and the margin cap. The committee's own noise is then the
spread that makes the model's selection chances match how often teams that
far from the cut line really got in.
"""

from __future__ import annotations

import datetime as dt
import re

import numpy as np
from scipy.stats import norm

from .config import ModelParams
from .data import espn
from .data.loader import selection_sunday
from .data.season import season_start

SEASONS = (2024, 2025, 2026)
# ESPN's label for the tournament's games, with either apostrophe.
NCAA = re.compile(r"Men.s Basketball Championship")
AT_LARGE = 36         # the 68-team field those seasons


def season(year: int) -> dict:
    """Every game to Selection Sunday, the conference champions, and the
    real field with its seeds."""
    start, sunday = season_start(year), selection_sunday(year)
    games = espn.season_games(start, dt.date(year, 4, 8), today=dt.date.today())
    played = [g for g in games if g["completed"] and g["home_points"] is not None
              and g["away_points"] is not None]
    before = [g for g in played if espn.eastern_day(g["date"]) <= sunday
              and g["season_type"] == 2]
    field, seed = set(), {}
    for g in played:
        if g["season_type"] == 3 and NCAA.search(g["note"]):
            for side, key in (("home", "home_seed"), ("away", "away_seed")):
                tid = g[side]["id"]
                field.add(tid)
                if g.get(key) and g[key] <= 16:
                    seed[tid] = g[key]
    # A conference champion is a team in the field that lost no conference
    # tournament game; ESPN's labels for the final vary too much to read.
    in_tourney, lost = set(), set()
    for g in before:
        # In-season events in November carry the same label, so only games
        # from late February on are conference tournaments.
        if g["kind"] == "TRNMNT" and espn.eastern_day(g["date"]) >= dt.date(year, 2, 20):
            for side in ("home", "away"):
                in_tourney.add(g[side]["id"])
            loser = g["away"] if g["home_points"] > g["away_points"] else g["home"]
            lost.add(loser["id"])
    champs = (in_tourney - lost) & field
    names = {}
    for g in before:
        for side in ("home", "away"):
            names[g[side]["id"]] = g[side]["school"]
    return {"year": year, "games": before, "champs": champs, "field": field,
            "seed": seed, "names": names}


def rate(data: dict, p: ModelParams, cap: float, bubble_rank: int) -> tuple[dict, dict]:
    """The margin rating and wins above bubble, as the kernel computes them."""
    count = {}
    for g in data["games"]:
        for s in ("home", "away"):
            count[g[s]["id"]] = count.get(g[s]["id"], 0) + 1
    d1 = {t for t, n in count.items() if n >= 15}
    ids = sorted(d1)
    col = {t: i for i, t in enumerate(ids)}
    rows = [g for g in data["games"] if g["home"]["id"] in d1 and g["away"]["id"] in d1]
    n = len(ids)
    a = np.zeros((n, n))
    b = np.zeros(n)
    for g in rows:
        h, w = col[g["home"]["id"]], col[g["away"]["id"]]
        m = g["home_points"] - g["away_points"] - (0.0 if g["neutral"] else p.hca)
        m = max(-cap, min(cap, m))
        a[h, h] += 1
        a[w, w] += 1
        a[h, w] -= 1
        a[w, h] -= 1
        b[h] += m
        b[w] -= m
    a += np.eye(n) * p.fit_shrink
    r = np.linalg.solve(a, b)
    r -= r.mean()
    rating = dict(zip(ids, r))
    bub = sorted(r, reverse=True)[bubble_rank]
    wab = {t: 0.0 for t in ids}
    for g in data["games"]:
        hid, aid = g["home"]["id"], g["away"]["id"]
        site = 0.0 if g["neutral"] else p.hca
        hw = g["home_points"] > g["away_points"]
        if hid in d1:
            opp = rating.get(aid, p.non_d1_rating)
            wab[hid] += hw - norm.cdf((bub - opp + site) / p.wab_sigma)
        if aid in d1:
            opp = rating.get(hid, p.non_d1_rating)
            wab[aid] += (not hw) - norm.cdf((bub - opp - site) / p.wab_sigma)
    return rating, wab


def pick(data: dict, rating: dict, wab: dict, kappa: float) -> tuple[set, dict]:
    """The at-large teams and every team's seed line, the model's way."""
    score = {t: rating[t] + kappa * wab[t] for t in rating}
    pool = sorted((t for t in score if t not in data["champs"]), key=lambda t: -score[t])
    # Teams that could not be picked (moving up to Division I) are skipped by
    # taking the best that the real committee could have chosen from.
    at_large = set(pool[:AT_LARGE])
    field = at_large | data["champs"]
    order = sorted(field, key=lambda t: -score.get(t, -99))
    line = {t: min(16, i // 4 + 1) for i, t in enumerate(order)}
    return at_large, line


def score_season(data, p, cap, bubble_rank, kappa):
    rating, wab = rate(data, p, cap, bubble_rank)
    at_large, line = pick(data, rating, wab, kappa)
    real_at_large = data["field"] - data["champs"]
    hits = len(at_large & real_at_large)
    errs = [abs(line[t] - data["seed"][t]) for t in data["field"]
            if t in line and t in data["seed"] and data["seed"][t] <= 12]
    return hits, float(np.mean(errs)) if errs else float("nan"), rating, wab


def committee_sd(data_all, p, cap, bubble_rank, kappa) -> float:
    """The committee's noise: the probit spread that best explains who got
    in, by each team's distance from the model's cut line."""
    gaps, got = [], []
    for data in data_all:
        rating, wab = rate(data, p, cap, bubble_rank)
        score = {t: rating[t] + kappa * wab[t] for t in rating}
        pool = sorted((t for t in score if t not in data["champs"]), key=lambda t: -score[t])
        cut = (score[pool[AT_LARGE - 1]] + score[pool[AT_LARGE]]) / 2
        real = data["field"] - data["champs"]
        for t in pool[:AT_LARGE + 30]:
            gaps.append(score[t] - cut)
            got.append(t in real)
    gaps, got = np.array(gaps), np.array(got)
    best, best_ll = 1.0, -1e18
    for sd in np.arange(0.3, 6.01, 0.1):
        pr = np.clip(norm.cdf(gaps / sd), 1e-6, 1 - 1e-6)
        ll = float(np.sum(np.where(got, np.log(pr), np.log(1 - pr))))
        if ll > best_ll:
            best, best_ll = float(sd), ll
    return best


def main() -> None:
    p = ModelParams()
    data_all = [season(y) for y in SEASONS]
    for d in data_all:
        print(f"{d['year']}: {len(d['games'])} games, {len(d['field'])} in the field, "
              f"{len(d['champs'])} champions found, {len(d['seed'])} seeds")
    bubble = AT_LARGE + 9
    results = []
    for cap in (10.0, 15.0, 20.0, 25.0, 40.0):
        for kappa in np.arange(0.0, 4.01, 0.25):
            hits, err = 0, []
            for d in data_all:
                h, e, *_ = score_season(d, p, cap, bubble, kappa)
                hits += h
                err.append(e)
            results.append((hits, -float(np.mean(err)), cap, float(kappa)))
    results.sort(reverse=True)
    print("best settings (at-large right out of 108, mean seed-line miss):")
    for hits, nerr, cap, kappa in results[:8]:
        print(f"  cap {cap:4.0f}  {kappa:.2f} points a win above bubble: "
              f"{hits} right, {-nerr:.2f} lines off")
    hits, nerr, cap, kappa = results[0]
    for d in data_all:
        h, e, rating, wab = score_season(d, p, cap, bubble, kappa)
        print(f"  {d['year']}: {h} of {AT_LARGE} at-large teams, seeds {e:.2f} lines off")
    sd = committee_sd(data_all, p, cap, bubble, kappa)
    print(f"committee noise: {sd:.1f} points")


if __name__ == "__main__":
    main()
