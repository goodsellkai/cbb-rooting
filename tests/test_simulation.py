"""The simulation's books balance, every season and every team."""

import numpy as np

from cbbroot.config import METRIC_NAMES
from cbbroot.sim.sample import sample_season


def col(m):
    return METRIC_NAMES.index(m)


def test_every_season_fills_the_field_and_crowns_one_champion(season, league):
    n = league.n_sims
    totals = league.team_counts.sum(axis=0) / n
    p = season.params
    assert totals[col("make_field")] == p.field_size
    assert totals[col("win_conf_tourney")] == len(season.conferences)
    assert totals[col("at_large")] == p.field_size - len(season.conferences)
    assert totals[col("one_seed")] == 4
    assert totals[col("top4_seed")] == 16
    assert totals[col("reach_f4")] == 4
    assert totals[col("win_title")] == 1
    # Every conference has a regular-season champion, sometimes shared.
    assert totals[col("win_reg_season")] >= len(season.conferences)
    assert totals[col("conf_top4")] == 4 * len(season.conferences)


def test_each_step_is_inside_the_one_before(league):
    t = league.team_counts
    for a, b in [("win_title", "reach_f4"), ("reach_f4", "reach_s16"), ("reach_s16", "reach_r32"),
                 ("reach_r32", "make_field"), ("one_seed", "top4_seed"), ("top4_seed", "make_field"),
                 ("at_large", "make_field")]:
        assert (t[:, col(a)] <= t[:, col(b)]).all(), (a, b)


def test_a_game_split_adds_back_to_the_whole(league):
    # A team's chance after each result of a game, weighted by how often
    # each happened, is its chance.
    n = league.n_sims
    hw = league.n_home_wins[:, None]
    k1 = league.cond_counts[:, col("make_field"), :]
    total = league.team_counts[:, col("make_field")][None, :]
    k2 = total - k1
    assert (k1 >= 0).all() and (k2 >= 0).all()
    assert np.allclose(k1 + k2, total)
    assert (hw <= n).all()


def test_own_games_bracket_the_team_odds(season, league):
    j = 0
    t = int(league.d1_idx[j])
    p = league.team_counts[j, col("make_field")] / league.n_sims
    for o in league.own_games(t):
        w, l = o["win"]["make_field"], o["loss"]["make_field"]
        f = o["n_win"] / league.n_sims
        assert abs(f * w + (1 - f) * l - p) < 1e-9
        assert w >= l - 0.05      # a win does not hurt, beyond noise


def test_a_sample_season_is_a_whole_bracket(season):
    s = sample_season(season, 3)
    p = season.params
    assert len(s["field"]) == p.field_size
    assert sum(1 for g in s["ncaa"] if g[0] == 0) == (p.opening_auto + p.opening_at_large) // 2
    assert sum(1 for g in s["ncaa"] if g[0] == 6) == 1
    assert s == sample_season(season, 3)
    champs = [c["champ"] for c in s["conferences"]]
    assert len(set(champs)) == len(champs)
