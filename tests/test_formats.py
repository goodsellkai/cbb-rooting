"""Conference tournament formats, and the bracket the kernel builds from one."""

import numpy as np

from cbbroot.data import conference_rules as CR
from cbbroot.sim import kernels as K


def test_the_standard_bracket_gives_byes_until_a_power_of_two():
    assert CR.standard(8) == (8,)
    assert CR.standard(11) == (6, 5)
    assert CR.standard(9) == (2, 7)
    assert CR.standard(12) == (8, 4)


def test_a_conference_keeps_its_format_or_falls_back():
    assert CR.tournament_format("SEC", 16).entries == (8, 4, 4)
    assert CR.tournament_format("Ivy League", 8).entries == (4,)
    # Too few members for the format played: the standard one.
    assert CR.tournament_format("SEC", 10).entries == (4, 6)
    assert CR.tournament_format("Pac-12", 9).estimated


# No games on the schedule: home sides, away sides, rows, range, margins.
NO_PINS = (np.zeros(0, dtype=np.int32), np.zeros(0, dtype=np.int32),
           np.zeros(0, dtype=np.int32), 0, 0, np.zeros(0))


def play(entries, n, hosted=0):
    """A tournament where the better seed always wins, and its log."""
    seeds = np.arange(n, dtype=np.int32)
    strength = np.array([100.0 - 10 * i for i in range(n)])
    log = np.zeros((K.MAX_LOG, 4), dtype=np.int32)
    log_n = np.zeros(1, dtype=np.int32)
    dead = np.zeros(n, dtype=np.uint8)
    K.seed_rng(1)
    champ, runner = K._conf_tourney(seeds, n, np.array(entries, dtype=np.int32), len(entries),
                                    hosted, dead, -1, -1, strength, 0.0, 0.001, log, log_n,
                                    *NO_PINS)
    return champ, runner, [tuple(log[i]) for i in range(log_n[0])]


def test_the_sec_bracket_pairs_as_the_sec_does():
    champ, runner, log = play([8, 4, 4], 16)
    assert (champ, runner) == (0, 1)
    first = sorted((w + 1, l + 1) for r, w, l, _ in log if r == 0)
    assert first == [(9, 16), (10, 15), (11, 14), (12, 13)]
    second = sorted((w + 1, l + 1) for r, w, l, _ in log if r == 1)
    assert second == [(5, 12), (6, 11), (7, 10), (8, 9)]
    third = sorted((w + 1, l + 1) for r, w, l, _ in log if r == 2)
    assert third == [(1, 8), (2, 7), (3, 6), (4, 5)]
    assert len(log) == 15


def test_every_format_pairs_off_evenly():
    for name in CR.SHORT.values():
        for n in range(4, 19):
            f = CR.tournament_format(name, n)
            assert CR.valid(f.entries), (name, n, f.entries)
            assert sum(f.entries) <= n
    assert not CR.valid((2, 2, 2, 2, 2))


def test_a_step_ladder_brings_the_top_two_in_for_the_semifinals():
    champ, _, log = play([4, 2, 2, 2], 10)
    assert champ == 0
    semis = sorted((w + 1, l + 1) for r, w, l, _ in log if r == 3)
    assert semis == [(1, 4), (2, 3)]
    assert len(log) == 9


def test_a_team_out_of_a_tournament_already_loses():
    seeds = np.arange(4, dtype=np.int32)
    strength = np.array([100.0, 90.0, 80.0, 70.0])
    dead = np.array([1, 0, 0, 0], dtype=np.uint8)
    log = np.zeros((K.MAX_LOG, 4), dtype=np.int32)
    n = np.zeros(1, dtype=np.int32)
    champ, _ = K._conf_tourney(seeds, 4, np.array([4], dtype=np.int32), 1, 0, dead, -1, -1,
                               strength, 0.0, 0.001, log, n, *NO_PINS)
    assert champ != 0
    # The game it really lost is logged as played, not as one to rate again.
    assert any(log[i, 2] == 0 and log[i, 3] == -1 for i in range(n[0]))


def test_a_game_on_the_schedule_is_played_as_drawn():
    # Seed 4 beats seed 1 in a game already drawn, though seed 1 is far better.
    seeds = np.arange(4, dtype=np.int32)
    strength = np.array([100.0, 90.0, 80.0, 0.0])
    log = np.zeros((K.MAX_LOG, 4), dtype=np.int32)
    n = np.zeros(1, dtype=np.int32)
    pins = (np.array([0], dtype=np.int32), np.array([3], dtype=np.int32),
            np.array([0], dtype=np.int32), 0, 1, np.array([-5.0]))
    K.seed_rng(3)
    champ, _ = K._conf_tourney(seeds, 4, np.array([4], dtype=np.int32), 1, 0,
                               np.zeros(4, dtype=np.uint8), -1, -1, strength, 0.0, 0.001,
                               log, n, *pins)
    assert (log[0, 1], log[0, 2]) == (3, 0)
    assert champ != 0
