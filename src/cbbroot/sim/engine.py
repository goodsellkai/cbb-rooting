"""Runs the kernel in batches and adds up the results.

Which team you are asking about never changed how a season played out, so one
set of simulations answers for all of them.

Unplayed games are simulated independently, so splitting those simulations by
the result of one game gives that game's effect. Both halves share the other
games' draws, so their difference is less noisy than two separate runs.

Two kinds of split are kept. Every Division I team's measures against the
games in the window (the weeks with a rooting guide), which is the guide; and
for every remaining game, its own two teams' measures, which is what each
team needs from its own schedule.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Callable

import numpy as np

from ..config import METRIC_NAMES, ModelParams, SimConfig
from ..data.season import SeasonState
from . import kernels
from .kernels import N_METRICS

MAX_WINS = 40
MAX_LINE = 17            # 0 out, 1-16 bracket lines, 17 lost in the opening round
MAX_CSEED = 24


@dataclass
class SimResults:
    """One team's view of a run. The raw simulations are not kept."""

    n_sims: int
    focus_idx: int
    focus_name: str
    metric_names: list[str]

    metric_counts: np.ndarray        # (M,) times the focus team achieved it
    cond_counts: np.ndarray          # (W, M) achieved AND home team won window game W
    n_home_wins: np.ndarray          # (W,) times the home team won window game W
    wins_hist: np.ndarray            # (MAX_WINS+1,) regular-season wins
    wins_metric: np.ndarray          # (MAX_WINS+1, M) achieved, by win total
    line_hist: np.ndarray            # (MAX_LINE+1,) bracket line
    cseed_hist: np.ndarray           # (MAX_CSEED+1,) conference tournament seed
    team_counts: np.ndarray          # (n_teams, M) league-wide tallies
    own: list[dict]                  # its own remaining games, each with both results

    window_games: list               # the SeasonState game dict per column W
    elapsed: float = 0.0
    params: ModelParams | None = None
    used_numba: bool = True

    @property
    def wins_mean(self) -> float:
        w = np.arange(self.wins_hist.size)
        return float((w * self.wins_hist).sum() / max(self.n_sims, 1))

    def metric(self, name: str) -> int:
        return self.metric_names.index(name)

    def probability(self, name: str) -> float:
        return float(self.metric_counts[self.metric(name)] / max(self.n_sims, 1))


@dataclass
class LeagueResults:
    """Every team's results from one set of simulations."""

    n_sims: int
    metric_names: list[str]
    d1_idx: np.ndarray               # team index behind each column
    n_teams: int

    team_counts: np.ndarray          # (n_d1, M)
    cond_counts: np.ndarray          # (W, M, n_d1)
    n_home_wins: np.ndarray          # (W,)
    rem_home_wins: np.ndarray        # (R,) times the home side won remaining game R
    rem_home_cond: np.ndarray        # (R, M) home side achieved it AND home won
    rem_away_cond: np.ndarray        # (R, M) away side achieved it AND home won
    wins_hist: np.ndarray            # (n_d1, MAX_WINS+1)
    wins_metric: np.ndarray          # (n_d1, MAX_WINS+1, M)
    line_hist: np.ndarray            # (n_d1, MAX_LINE+1)
    cseed_hist: np.ndarray           # (n_d1, MAX_CSEED+1)
    # Per conference: its teams, and how often each (winner, loser) pair
    # played its tournament final.
    finals: dict

    window_games: list
    rem_games: list
    names: list[str]

    elapsed: float = 0.0
    params: ModelParams | None = None
    used_numba: bool = True

    def slot(self, team_idx: int) -> int:
        hit = np.flatnonzero(self.d1_idx == team_idx)
        if not hit.size:
            raise ValueError(f"team index {team_idx} is not a Division I team here")
        return int(hit[0])

    def own_games(self, team_idx: int) -> list[dict]:
        """A team's remaining games, each with its measures after a win and
        after a loss."""
        j = self.slot(team_idx)
        n = self.n_sims
        totals = self.team_counts[j].astype(np.float64)
        out = []
        for r, g in enumerate(self.rem_games):
            if team_idx not in (g["home_idx"], g["away_idx"]):
                continue
            hw = float(self.rem_home_wins[r])
            aw = n - hw
            if g["home_idx"] == team_idx:
                won = self.rem_home_cond[r].astype(np.float64)
                n_win, n_loss = hw, aw
                after_win = won / max(n_win, 1)
                after_loss = (totals - won) / max(n_loss, 1)
            else:
                lost = self.rem_away_cond[r].astype(np.float64)
                n_win, n_loss = aw, hw
                after_win = (totals - lost) / max(n_win, 1)
                after_loss = lost / max(n_loss, 1)
            out.append({"game": g, "n_win": int(n_win), "n_loss": int(n_loss),
                        "win": dict(zip(self.metric_names, after_win.tolist())),
                        "loss": dict(zip(self.metric_names, after_loss.tolist()))})
        return out

    def for_team(self, team_idx: int) -> SimResults:
        """One team's slice, in the shape the rooting guide expects."""
        j = self.slot(team_idx)
        wide = np.zeros((self.n_teams, len(self.metric_names)), dtype=np.int64)
        wide[self.d1_idx] = self.team_counts
        return SimResults(
            n_sims=self.n_sims, focus_idx=team_idx, focus_name=self.names[j],
            metric_names=list(self.metric_names),
            metric_counts=self.team_counts[j].copy(),
            cond_counts=np.ascontiguousarray(self.cond_counts[:, :, j]),
            n_home_wins=self.n_home_wins,
            wins_hist=self.wins_hist[j].copy(),
            wins_metric=self.wins_metric[j].copy(),
            line_hist=self.line_hist[j].copy(),
            cseed_hist=self.cseed_hist[j].copy(),
            team_counts=wide, own=self.own_games(team_idx),
            window_games=self.window_games,
            elapsed=self.elapsed, params=self.params, used_numba=self.used_numba)


def _thread_count() -> int:
    try:
        import numba
        return max(int(numba.get_num_threads()), 1)
    except Exception:  # noqa: BLE001
        return 1


def run_league(state: SeasonState, cfg: SimConfig | None = None,
               window_weeks: tuple[int, ...] | None = None,
               progress: Callable[[int, int], None] | None = None,
               window_days: tuple[str, ...] = ()) -> LeagueResults:
    """Simulate the rest of the season and record every team."""
    cfg = cfg or SimConfig()
    if window_weeks is None and window_days:
        window_weeks = ()
    if window_weeks is None:
        w = state.default_week()
        window_weeks = (w, w + 1)
    ki = state.kernel_inputs(window_weeks, window_days)
    p = state.params

    d1_idx = ki.d1_idx
    n_d1 = int(d1_idx.size)
    n_win = int(ki.window.size)
    n_rem = int(ki.rem_idx.size)
    n_conf = len(state.conferences)
    max_c = max((len(c.team_idxs) for c in state.conferences), default=1)

    n_sims = int(cfg.n_sims)
    batch = int(min(cfg.batch_size, n_sims))
    n_chunks = max(_thread_count() * 2, 1)
    sims_per_chunk = max(1, math.ceil(batch / n_chunks))
    n_chunks = max(1, math.ceil(batch / sims_per_chunk))

    team_counts = np.zeros((n_d1, N_METRICS), dtype=np.int64)
    cond_counts = np.zeros((n_win, N_METRICS, n_d1), dtype=np.int64)
    n_home_wins = np.zeros(n_win, dtype=np.int64)
    rem_home_wins = np.zeros(n_rem, dtype=np.int64)
    rem_home_cond = np.zeros((n_rem, N_METRICS), dtype=np.int64)
    rem_away_cond = np.zeros((n_rem, N_METRICS), dtype=np.int64)

    out_hw = np.zeros((batch, n_win), dtype=np.uint8)
    out_rem = np.zeros((batch, n_rem), dtype=np.uint8)
    out_metrics = np.zeros((batch, N_METRICS, n_d1), dtype=np.uint8)
    h_wins = np.zeros((n_chunks, n_d1, MAX_WINS + 1), dtype=np.int64)
    h_rec = np.zeros((n_chunks, n_d1, MAX_WINS + 1, N_METRICS), dtype=np.int64)
    h_line = np.zeros((n_chunks, n_d1, MAX_LINE + 1), dtype=np.int64)
    h_cseed = np.zeros((n_chunks, n_d1, MAX_CSEED + 1), dtype=np.int64)
    h_final = np.zeros((n_chunks, n_conf, max_c, max_c), dtype=np.int64)

    # Each remaining game's two sides as Division I columns, -1 outside it.
    col_of = np.full(ki.n_teams, -1, dtype=np.int64)
    col_of[d1_idx] = np.arange(n_d1)
    rem_h = col_of[ki.g_home[ki.rem_idx]]
    rem_a = col_of[ki.g_away[ki.rem_idx]]

    t0 = time.perf_counter()
    done = 0
    b = 0
    while done < n_sims:
        this = min(batch, n_sims - done)
        kernels.simulate_batch(
            this, sims_per_chunk, int(cfg.seed) + b * 104729,
            ki.n_teams, ki.strength, ki.rating_sd, ki.is_d1, ki.eligible, ki.conf_of,
            ki.g_home, ki.g_away, ki.g_neutral, ki.g_conf, ki.g_done, ki.g_margin,
            ki.rem_idx, ki.d1_idx, ki.window,
            ki.c_ptr, ki.c_members, ki.c_gptr, ki.c_games, ki.c_eptr, ki.c_entries,
            ki.c_nqual, ki.c_hosted, ki.c_champ_fixed, ki.c_runner_fixed, ki.dead,
            ki.tb_steps,
            ki.g_kind, ki.cp_ptr, ki.cp_a, ki.cp_b, ki.cp_row, ki.np_a, ki.np_b, ki.np_row,
            ki.fx_on, ki.fx_slot, ki.fx_line, ki.fx_region, ki.fx_bid,
            p.hca, p.sigma, p.margin_cap, p.fit_shrink, p.fit_iterations,
            p.wab_points, p.wab_sigma, p.bubble_rank, p.committee_sd,
            p.field_size, p.opening_auto, p.opening_at_large,
            n_chunks, ki.local_of, out_hw, out_metrics, out_rem,
            h_wins, h_rec, h_line, h_cseed, h_final)

        hw = out_hw[:this]
        mt = out_metrics[:this]
        rw = out_rem[:this]
        team_counts += mt.sum(axis=0, dtype=np.int64).T
        n_home_wins += hw.sum(axis=0, dtype=np.int64)
        rem_home_wins += rw.sum(axis=0, dtype=np.int64)
        if n_win:
            # (W x S) @ (S x T) per metric: every game-by-team joint count.
            hwf = hw.T.astype(np.float32)
            for mi in range(N_METRICS):
                cond_counts[:, mi, :] += np.rint(
                    hwf @ mt[:, mi, :].astype(np.float32)).astype(np.int64)
        if n_rem:
            for side, cols, dest in ((0, rem_h, rem_home_cond), (1, rem_a, rem_away_cond)):
                ok = cols >= 0
                safe = np.where(ok, cols, 0)
                for mi in range(N_METRICS):
                    got = mt[:, mi, :][:, safe]                  # (S, R)
                    dest[:, mi] += np.where(ok, (got & rw).sum(axis=0, dtype=np.int64), 0)

        done += this
        b += 1
        if progress:
            progress(done, n_sims)

    final = h_final.sum(axis=0)
    finals = {}
    for c in state.conferences:
        members = sorted(c.team_idxs)
        k = len(members)
        finals[c.name] = {"teams": members, "won": final[c.idx, :k, :k].copy()}

    window_games = [ki.game_of_row[int(i)] for i in ki.window]
    rem_games = [ki.game_of_row[int(i)] for i in ki.rem_idx]
    return LeagueResults(
        n_sims=n_sims, metric_names=list(METRIC_NAMES), d1_idx=d1_idx,
        n_teams=ki.n_teams, team_counts=team_counts, cond_counts=cond_counts,
        n_home_wins=n_home_wins, rem_home_wins=rem_home_wins,
        rem_home_cond=rem_home_cond, rem_away_cond=rem_away_cond,
        wins_hist=h_wins.sum(axis=0), wins_metric=h_rec.sum(axis=0),
        line_hist=h_line.sum(axis=0), cseed_hist=h_cseed.sum(axis=0),
        finals=finals, window_games=window_games, rem_games=rem_games,
        names=[state.teams[int(t)].school for t in d1_idx],
        elapsed=time.perf_counter() - t0, params=p, used_numba=kernels.HAVE_NUMBA)


def run(state: SeasonState, focus: str | int, cfg: SimConfig | None = None,
        progress: Callable[[int, int], None] | None = None) -> SimResults:
    """Simulate the season and return one team's view."""
    if isinstance(focus, int):
        focus_idx = focus
    else:
        team = state.team_by_name(focus)
        if team is None:
            raise ValueError(f"unknown team: {focus!r}")
        focus_idx = team.idx
    return run_league(state, cfg, progress=progress).for_team(focus_idx)
