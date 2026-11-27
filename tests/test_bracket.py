"""The NCAA tournament from Selection Sunday on: the real bracket, played."""

import numpy as np

from cbbroot.data.season import ncaa_region, ncaa_round
from cbbroot.sim import kernels as K


def test_rounds_and_regions_read_off_espn_notes():
    note = "NCAA Men's Basketball Championship - West Region - First Four"
    assert (ncaa_round(note), ncaa_region(note)) == (0, "West")
    assert ncaa_round("NCAA Men's Basketball Championship - East Region - 1st Round") == 1
    assert ncaa_round("NCAA Men's Basketball Championship - South Region - Elite 8") == 4
    final_four = "NCAA Men's Basketball Championship - Final Four"
    assert (ncaa_round(final_four), ncaa_region(final_four)) == (5, None)
    assert ncaa_round("NCAA Men's Basketball Championship - National Championship") == 6


def bracket(pins=None, n_extra=2):
    """64 places, team t in place t with strength falling down the list, and
    one opening-round pair in the last place."""
    n = 64 + n_extra
    slot = np.full((64, 2), -1, dtype=np.int32)
    slot[:, 0] = np.arange(64)
    slot[63] = (63, 64)
    line = np.zeros(n, dtype=np.int32)
    for p in range(64):
        line[p] = K.REGION_ORDER[p % 16]
    line[64] = line[63]
    region = np.array([p // 16 for p in range(64)] + [3] * n_extra, dtype=np.int32)
    bid = np.ones(n, dtype=np.uint8)
    pa, pb, margin = (pins or ([], [], []))
    rows = np.arange(len(pa), dtype=np.int32)
    out = {k: np.zeros(n, dtype=np.int32) for k in ("bid", "line", "region", "round")}
    metrics = np.zeros((n, K.N_METRICS), dtype=np.uint8)
    nlog = np.zeros((80, 4), dtype=np.int32)
    nlog_n = np.zeros(1, dtype=np.int32)
    strength = np.linspace(30, -30, n)
    K.seed_rng(7)
    K._fixed_bracket(slot, line, region, bid, np.array(pa, dtype=np.int32),
                     np.array(pb, dtype=np.int32), rows, np.array(margin, dtype=np.float64),
                     strength, 0.0, 0.001, out["bid"], out["line"], out["region"],
                     out["round"], metrics, nlog, nlog_n)
    return metrics, out, nlog[:nlog_n[0]]


def test_the_bracket_is_played_to_one_champion():
    metrics, out, log = bracket()
    assert metrics[:, K.M_TITLE].sum() == 1
    assert metrics[:, K.M_FINAL].sum() == 2
    assert metrics[:, K.M_F4].sum() == 4
    assert metrics[:, K.M_E8].sum() == 8
    assert metrics[:, K.M_FIELD].sum() == 65
    assert len(log) == 64          # one opening-round game and 63 more
    assert metrics[0, K.M_TITLE] == 1   # the best team, with almost no noise


def test_a_game_already_played_keeps_its_result():
    # Place 1 beat place 0 by 4: the best team is out in the first round.
    metrics, out, _ = bracket(pins=([0], [1], [-4.0]))
    assert metrics[0, K.M_R32] == 0 and metrics[1, K.M_R32] == 1
    assert out["round"][0] == 1
    assert metrics[:, K.M_TITLE].sum() == 1
