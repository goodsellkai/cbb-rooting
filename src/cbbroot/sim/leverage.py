"""Turns simulation counts into the rooting guide.

For each game in the window, a team's chance at each measure is split by who
won it. The difference is the game's swing for that team; whether it can be
told from simulation noise is a two-proportion test, with the false discovery
rate held at ``fdr_q`` across each week's games and each measure.
"""

from __future__ import annotations

import numpy as np

from ..config import METRIC_NAMES
from ..data.season import SeasonState
from ..stats import benjamini_hochberg, newcombe_diff_ci, prop_diff_pvalue, wilson_ci
from .engine import LeagueResults

# The measures each game's swing is kept for: every one, since each is a
# button on a team's page that switches its guide.
SWING_METRICS = list(METRIC_NAMES)


def swings(lg: LeagueResults, j: int, alpha: float = 0.05, fdr_q: float = 0.05,
           metrics: list[str] = SWING_METRICS) -> dict:
    """Every window game's effect on team column ``j``, by measure: the
    chance after each result, the difference, its interval and whether it
    survives the false discovery rate within its week."""
    mi = np.array([lg.metric_names.index(m) for m in metrics])
    n = float(lg.n_sims)
    n1 = lg.n_home_wins.astype(np.float64)[:, None]
    n2 = n - n1
    k1 = lg.cond_counts[:, mi, j].astype(np.float64)
    k2 = lg.team_counts[j, mi].astype(np.float64)[None, :] - k1
    ok = (n1 > 0) & (n2 > 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        p1 = np.where(n1 > 0, k1 / np.maximum(n1, 1), np.nan)
        p2 = np.where(n2 > 0, k2 / np.maximum(n2, 1), np.nan)
        delta, lo, hi = newcombe_diff_ci(k1, n1, k2, n2, alpha)
        pv = prop_diff_pvalue(k1, n1, k2, n2)
    pv = np.where(ok, pv, 1.0)
    sig = np.zeros_like(pv, dtype=bool)
    weeks = np.array([g["week"] for g in lg.window_games])
    for w in np.unique(weeks):
        rows = np.flatnonzero(weeks == w)
        for c in range(len(metrics)):
            rej, _ = benjamini_hochberg(pv[rows, c], fdr_q)
            sig[rows, c] = rej
    return {"metrics": metrics, "p_if_home": p1, "p_if_away": p2,
            "delta": np.where(ok, delta, np.nan), "lo": lo, "hi": hi,
            "sig": sig & ok, "n_home": n1[:, 0], "n_away": n2[:, 0]}


def headline(lg: LeagueResults, j: int, alpha: float = 0.05) -> dict:
    """A team's chance at every measure, with its interval."""
    k = lg.team_counts[j]
    lo, hi = wilson_ci(k, lg.n_sims, alpha)
    return {m: {"p": float(k[i] / lg.n_sims), "lo": float(np.asarray(lo)[i]),
                "hi": float(np.asarray(hi)[i])}
            for i, m in enumerate(lg.metric_names)}


def league_all(state: SeasonState, lg: LeagueResults) -> list[dict]:
    """Every Division I team's odds for every measure."""
    probs = lg.team_counts / max(lg.n_sims, 1)
    out = []
    for j, t in enumerate(lg.d1_idx):
        team = state.teams[int(t)]
        out.append({"idx": team.idx, "team": team.school, "conference": team.conference,
                    "rating": team.rating, "p": dict(zip(METRIC_NAMES, probs[j].tolist()))})
    return out
