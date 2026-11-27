"""One simulated season in full, for the Sim a season page.

The same season function every simulation runs, called once with its
working arrays kept: every conference's standings and tournament, the
committee's seed list, the opening round and the bracket.
"""

from __future__ import annotations

import numpy as np

from . import kernels as K
from .kernels import N_METRICS


def sample_season(state, seed: int, ki=None) -> dict:
    ki = ki or state.kernel_inputs(())
    p = state.params
    n, n_g, n_conf = ki.n_teams, ki.g_home.size, len(state.conferences)
    f = lambda dt: np.zeros(n, dtype=dt)
    strength, wins, losses, cw, cl = f(np.float64), f(np.int32), f(np.int32), f(np.int32), f(np.int32)
    conf_seed, fit, deg, acc, wab, score = (f(np.int32), f(np.float64), f(np.float64),
                                            f(np.float64), f(np.float64), f(np.float64))
    bid, line, region, ncaa_round = f(np.int32), f(np.int32), f(np.int32), f(np.int32)
    margin = np.zeros(n_g, dtype=np.float64)
    home_won = np.zeros(n_g, dtype=np.uint8)
    champ = np.zeros(n_conf, dtype=np.int32)
    runner = np.zeros(n_conf, dtype=np.int32)
    reg_champ = np.zeros(n_conf, dtype=np.int32)
    or_team = np.zeros(p.opening_auto + p.opening_at_large + 2, dtype=np.int32)
    metrics = np.zeros((n, N_METRICS), dtype=np.uint8)
    tlog = np.zeros((n_conf, K.MAX_LOG, 4), dtype=np.int32)
    tlog_n = np.zeros(n_conf, dtype=np.int32)
    nlog = np.zeros((80, 4), dtype=np.int32)
    nlog_n = np.zeros(1, dtype=np.int32)
    K.seed_rng(int(seed))
    K._season(n, ki.strength, ki.rating_sd, ki.is_d1, ki.eligible, ki.conf_of,
              ki.g_home, ki.g_away, ki.g_neutral, ki.g_conf, ki.g_done, ki.g_margin,
              ki.rem_idx, ki.d1_idx,
              ki.c_ptr, ki.c_members, ki.c_gptr, ki.c_games, ki.c_eptr, ki.c_entries,
              ki.c_nqual, ki.c_hosted, ki.c_champ_fixed, ki.c_runner_fixed, ki.dead,
              ki.tb_steps,
              ki.g_kind, ki.cp_ptr, ki.cp_a, ki.cp_b, ki.cp_row, ki.np_a, ki.np_b, ki.np_row,
              ki.fx_on, ki.fx_slot, ki.fx_line, ki.fx_region, ki.fx_bid,
              p.hca, p.sigma, p.margin_cap, p.fit_shrink, p.fit_iterations,
              p.wab_points, p.wab_sigma, p.bubble_rank, p.committee_sd,
              p.field_size, p.opening_auto, p.opening_at_large,
              strength, margin, wins, losses, cw, cl, home_won,
              conf_seed, champ, runner, reg_champ,
              fit, deg, acc, wab, score, bid, line, region, or_team,
              ncaa_round, metrics, tlog, tlog_n, nlog, nlog_n)

    confs = []
    for c in state.conferences:
        members = sorted(c.team_idxs, key=lambda t: conf_seed[t])
        games = [[int(x) for x in tlog[c.idx, i]] for i in range(tlog_n[c.idx])]
        confs.append({
            "name": c.name,
            "standings": [[int(t), int(cw[t]), int(cl[t]), int(wins[t]), int(losses[t])]
                          for t in members],
            "reg": [int(t) for t in members if metrics[t, K.M_REG]],
            "champ": int(champ[c.idx]), "runner": int(runner[c.idx]), "games": games})
    if ki.fx_on:
        # The real field, by line and region; nobody was left out by this season.
        field = sorted((int(t) for t in range(n) if ki.fx_line[t] > 0),
                       key=lambda t: (ki.fx_line[t], ki.fx_region[t]))
        out = []
    else:
        field = sorted((int(t) for t in range(n) if bid[t] > 0), key=lambda t: -score[t])
        # The teams just left out, for the bubble.
        out = sorted((int(t) for t in ki.d1_idx if bid[t] == 0 and ki.eligible[t]),
                     key=lambda t: -score[t])[:4]
    return {
        "seed": int(seed),
        "fixed": bool(ki.fx_on),
        "regions": list(ki.regions),
        "conferences": confs,
        "field": [[t, int(bid[t]), int(line[t]), int(region[t]), int(ncaa_round[t])]
                  for t in field],
        "first_out": out,
        "ncaa": [[int(x) for x in nlog[i]] for i in range(nlog_n[0])],
        "records": {int(t): [int(wins[t]), int(losses[t])] for t in ki.d1_idx},
    }
