"""Numba kernel that simulates the rest of a college basketball season.

Works on flat numpy arrays so numba can compile it. Without numba the same
code runs as plain Python.

Each simulated season:
1. draws a true strength for every team around its rating, once, since a team
   the rating misjudges is misjudged all season
2. plays every remaining regular-season game
3. orders each conference with its tiebreakers and plays its tournament
4. rates the whole season the way the committee's sheets do, a margin rating
   and wins above bubble, and adds the committee's own judgment
5. takes the automatic bids, picks the at-large teams, seeds all 76 and
   plays the opening round and the bracket

Metric columns follow config.METRIC_NAMES.
"""

from __future__ import annotations

import math

import numpy as np

try:  # pragma: no cover - exercised by whichever branch the machine takes
    from numba import njit, prange
    HAVE_NUMBA = True
except ImportError:  # pragma: no cover
    HAVE_NUMBA = False

    def njit(*args, **kwargs):
        def wrap(fn):
            return fn
        return wrap(args[0]) if args and callable(args[0]) else wrap

    prange = range

# Metric columns. Must match config.METRIC_NAMES.
M_FIELD = 0          # in the 76-team field
M_ATLARGE = 1        # in it on an at-large bid
M_AUTO = 2           # won its conference tournament
M_REG = 3            # won or shared the regular-season title
M_CONF_TOP4 = 4      # a top-4 seed in its conference tournament
M_SEED4 = 5          # a top-4 seed in the bracket
M_SEED1 = 6          # a 1 seed
M_R32 = 7            # won a game in the round of 64
M_S16 = 8
M_E8 = 9
M_F4 = 10
M_FINAL = 11         # in the title game
M_TITLE = 12
N_METRICS = 13

# Tiebreak steps and flags, as in data/conference_rules.py.
TB_END = 0
TB_H2H = 1
TB_NEXT = 3
TB_RATING = 7

# The bracket: 4 regions of 16, and the order seeds meet in a region.
REGION_ORDER = np.array([1, 16, 8, 9, 5, 12, 4, 13, 6, 11, 3, 14, 7, 10, 2, 15],
                        dtype=np.int32)
MAX_ROUNDS = 8       # rounds a conference tournament can have
MAX_LOG = 160        # games kept per conference tournament log (sample seasons)

_SQRT2 = 1.4142135623730951


@njit(cache=True, inline="always")
def _ncdf(x):
    return 0.5 * math.erfc(-x / _SQRT2)


@njit(cache=True)
def _break_tie(grp, n, res, pct, rating, members, steps, n_m, val, keep, cm):
    """Pick one team out of a tied group, by the steps given.

    Head-to-head among the tied teams (a team that beat all the others goes
    through, one that lost to all of them drops out), then the record
    against the teams highest in the standings, then the rating. ``grp[:n]``
    holds local member indices and is narrowed in place.
    """
    k = 0
    for _guard in range(200):
        if n == 1:
            return grp[0]
        code = steps[k] if k < steps.shape[0] else TB_RATING
        if code == TB_END:
            code = TB_RATING

        if code == TB_H2H:
            complete = True
            for a in range(n):
                for b in range(a + 1, n):
                    if res[grp[a], grp[b]] + res[grp[b], grp[a]] == 0:
                        complete = False
            if complete:
                for a in range(n):
                    w = 0
                    l = 0
                    for b in range(n):
                        if b != a:
                            w += res[grp[a], grp[b]]
                            l += res[grp[b], grp[a]]
                    val[a] = w / (w + l) if w + l > 0 else 0.0
            else:
                for a in range(n):
                    all_won = True
                    for b in range(n):
                        if b != a and not (res[grp[a], grp[b]] > 0
                                           and res[grp[b], grp[a]] == 0):
                            all_won = False
                            break
                    if all_won:
                        return grp[a]
                dropped = -1
                for a in range(n):
                    all_lost = True
                    for b in range(n):
                        if b != a and not (res[grp[b], grp[a]] > 0
                                           and res[grp[a], grp[b]] == 0):
                            all_lost = False
                            break
                    if all_lost:
                        dropped = a
                        break
                if dropped >= 0:
                    for a in range(dropped, n - 1):
                        grp[a] = grp[a + 1]
                    n -= 1
                    k = 0
                    continue
                for a in range(n):
                    val[a] = 0.0

        elif code == TB_NEXT:
            # The record against the teams highest in the standings, a level
            # of the standings at a time, until one tied team is ahead.
            for o in range(n_m):
                cm[o] = 1
                for a in range(n):
                    if grp[a] == o:
                        cm[o] = 0
                if cm[o] == 1:
                    for a in range(n):
                        if res[grp[a], o] + res[o, grp[a]] == 0:
                            cm[o] = 0
                            break
            level = 2.0
            split = False
            while not split:
                nxt = -1.0
                for o in range(n_m):
                    if cm[o] == 1 and pct[o] < level - 1e-12 and pct[o] > nxt:
                        nxt = pct[o]
                if nxt < 0.0:
                    break
                level = nxt
                for a in range(n):
                    w = 0
                    l = 0
                    for o in range(n_m):
                        if cm[o] == 1 and abs(pct[o] - level) <= 1e-12:
                            w += res[grp[a], o]
                            l += res[o, grp[a]]
                    val[a] = w / (w + l) if w + l > 0 else 0.0
                for a in range(1, n):
                    if abs(val[a] - val[0]) > 1e-12:
                        split = True
            if not split:
                for a in range(n):
                    val[a] = 0.0

        else:
            for a in range(n):
                val[a] = rating[members[grp[a]]]

        top = val[0]
        for a in range(1, n):
            if val[a] > top:
                top = val[a]
        m = 0
        for a in range(n):
            if val[a] >= top - 1e-12:
                keep[m] = grp[a]
                m += 1
        if m == n:
            if code == TB_RATING:
                return grp[0]
            k += 1
            continue
        if m == 1:
            return keep[0]
        for a in range(m):
            grp[a] = keep[a]
        n = m
        k = 0 if n == 2 else k + 1
    return grp[0]


@njit(cache=True)
def _order_conference(members, n_m, cw, cl, rating, games, g_lo, g_hi,
                      g_home, g_away, home_won, steps, order, pct, res):
    """Order a conference best to worst into ``order`` (local indices): the
    best conference winning percentage first, ties broken by ``steps`` one
    place at a time, so a tie for second starts over once first is taken."""
    for j in range(n_m):
        t = members[j]
        played = cw[t] + cl[t]
        pct[j] = cw[t] / played if played > 0 else 0.0
        for q in range(n_m):
            res[j, q] = 0
    for gi in range(g_lo, g_hi):
        g = games[gi]
        a = -1
        b = -1
        for j in range(n_m):
            if members[j] == g_home[g]:
                a = j
            elif members[j] == g_away[g]:
                b = j
        if a < 0 or b < 0:
            continue
        if home_won[g] == 1:
            res[a, b] += 1
        else:
            res[b, a] += 1
    taken = np.zeros(n_m, dtype=np.uint8)
    grp = np.zeros(n_m, dtype=np.int32)
    keep = np.zeros(n_m, dtype=np.int32)
    val = np.zeros(n_m, dtype=np.float64)
    cm = np.zeros(n_m, dtype=np.uint8)
    for p in range(n_m):
        best = -1.0
        for j in range(n_m):
            if taken[j] == 0 and pct[j] > best:
                best = pct[j]
        n = 0
        for j in range(n_m):
            if taken[j] == 0 and abs(pct[j] - best) <= 1e-12:
                grp[n] = j
                n += 1
        pick = _break_tie(grp, n, res, pct, rating, members, steps, n_m, val, keep, cm)
        order[p] = pick
        taken[pick] = 1


@njit(cache=True, inline="always")
def _play(a, b, a_home, strength, hca, sigma):
    """Margin of ``a`` over ``b``: a's true edge, home court, and the game."""
    mu = strength[a] - strength[b] + (hca if a_home == 1 else 0.0)
    return mu + sigma * np.random.standard_normal()


@njit(cache=True, inline="always")
def _pinned(a, b, pa, pb, prow, lo, hi, margin):
    """The margin of ``a`` over ``b`` in a game already on the schedule
    between the two, drawn with the rest of the season, or nan if there is
    none. ``pa``/``pb`` are each game's home and away sides."""
    for k in range(lo, hi):
        if pa[k] == a and pb[k] == b:
            return margin[prow[k]]
        if pa[k] == b and pb[k] == a:
            return -margin[prow[k]]
    return np.nan


@njit(cache=True)
def _conf_tourney(seeds, n_qual, entries, n_rounds_in, hosted, dead, fixed_champ,
                  fixed_runner, strength, hca, sigma, log, n_log,
                  pa, pb, prow, p_lo, p_hi, margin):
    """Play one conference tournament from its seeds (team ids, best first).

    ``entries`` is how many teams start in each round, worst seeds first: the
    SEC's [8, 4, 4] starts seeds 9-16 in the first round, 5-8 in the second
    and 1-4 in the third. Each round lines up the teams still in by the best
    seed each of them carries, and pairs the best with the worst, which is
    every fixed bracket conferences use. Rounds in ``hosted`` (a bit each) are
    played at the better seed's gym. Returns the champion and the runner-up,
    and writes each game to ``log`` as (round, winner, loser, margin).

    A team that has already lost (``dead``) loses again; that game is logged
    with a margin of -1, since the real one is already among the season's
    games and must not count twice in the committee's sheets. A
    game already scheduled between two teams (``pa``/``pb`` from ``p_lo``
    to ``p_hi``) takes the result drawn for it with the rest of the
    season, so the rooting guide can split on it.
    """
    n_log[0] = 0
    if fixed_champ >= 0:
        return fixed_champ, fixed_runner
    team = np.zeros(2 * n_qual + 2, dtype=np.int32)
    slot = np.zeros(2 * n_qual + 2, dtype=np.int32)
    n_in = 0
    entered = 0
    r = 0
    while True:
        # This round's new teams: the next-best block of seeds.
        e = entries[r] if r < n_rounds_in else 0
        for k in range(e):
            sd = n_qual - entered - e + k        # 0-based seed
            team[n_in] = seeds[sd]
            slot[n_in] = sd
            n_in += 1
        entered += e
        if n_in == 1 and entered == n_qual:
            return team[0], -1
        # Sort by slot, best first.
        for a in range(1, n_in):
            kt = team[a]
            ks = slot[a]
            b = a - 1
            while b >= 0 and slot[b] > ks:
                team[b + 1] = team[b]
                slot[b + 1] = slot[b]
                b -= 1
            team[b + 1] = kt
            slot[b + 1] = ks
        half = n_in // 2
        nt = np.zeros(half, dtype=np.int32)
        ns = np.zeros(half, dtype=np.int32)
        runner = -1
        for k in range(half):
            a = team[k]
            b = team[n_in - 1 - k]
            home = 1 if (hosted >> r) & 1 else 0
            logged = True
            if dead[a] == 1 and dead[b] == 0:
                m = -1.0
                logged = False
            elif dead[b] == 1 and dead[a] == 0:
                m = 1.0
                logged = False
            else:
                m = _pinned(a, b, pa, pb, prow, p_lo, p_hi, margin)
                if np.isnan(m):
                    m = _play(a, b, home, strength, hca, sigma)
            if m > 0:
                nt[k], ns[k] = a, slot[k]
                runner = b
            else:
                nt[k], ns[k] = b, slot[k]
                runner = a
            if n_log[0] < log.shape[0]:
                i = n_log[0]
                log[i, 0] = r
                log[i, 1] = nt[k]
                log[i, 2] = runner
                log[i, 3] = int(round(abs(m))) if logged else -1
                n_log[0] = i + 1
        for k in range(half):
            team[k] = nt[k]
            slot[k] = ns[k]
        n_in = half
        r += 1
        if n_in == 1 and entered >= n_qual:
            return team[0], runner
        if r > 64:
            return team[0], runner


@njit(cache=True)
def _fit_rating(n_teams, is_d1, start, n_games, gh, ga, gm, ghome, hca, cap, lam,
                n_iter, r, deg, acc):
    """A margin rating over every game between two Division I teams: the
    ratings that best explain each margin after home court, with margins
    capped so a rout counts like a comfortable win, and pulled a little
    toward zero. The committee's NET is built the same way. Gauss-Seidel,
    started from the true strengths so a few sweeps do."""
    for t in range(n_teams):
        r[t] = start[t] if is_d1[t] == 1 else 0.0
        deg[t] = 0.0
    for g in range(n_games):
        deg[gh[g]] += 1.0
        deg[ga[g]] += 1.0
    for _it in range(n_iter):
        for t in range(n_teams):
            acc[t] = 0.0
        for g in range(n_games):
            h = gh[g]
            a = ga[g]
            m = gm[g] - (hca if ghome[g] == 1 else 0.0)
            if m > cap:
                m = cap
            elif m < -cap:
                m = -cap
            acc[h] += m + r[a]
            acc[a] += -m + r[h]
        mean = 0.0
        n_d1 = 0
        for t in range(n_teams):
            if is_d1[t] == 1 and deg[t] > 0:
                r[t] = acc[t] / (deg[t] + lam)
                mean += r[t]
                n_d1 += 1
        if n_d1 > 0:
            mean /= n_d1
            for t in range(n_teams):
                if is_d1[t] == 1:
                    r[t] -= mean


@njit(cache=True)
def _fixed_bracket(fx_slot, fx_line, fx_region, fx_bid, pa, pb, prow,
                   margin, strength, hca, sigma, bid, line, region,
                   ncaa_round, metrics, nlog, nlog_n):
    """The real bracket, from Selection Sunday on. ``fx_slot`` holds the 64
    places in playing order (the first region's 16 in bracket order, then
    the region it meets in the national semifinal, then the other two),
    each a team or an opening-round pair. A game already played keeps its
    result and one on the schedule takes the result drawn for it; the rest
    are played here."""
    n_np = pa.shape[0]
    for t in range(fx_line.shape[0]):
        if fx_line[t] > 0:
            bid[t] = fx_bid[t]
            region[t] = fx_region[t]
            metrics[t, M_FIELD] = 1
            if fx_bid[t] == 1:
                metrics[t, M_ATLARGE] = 1
            if fx_line[t] <= 4:
                metrics[t, M_SEED4] = 1
            if fx_line[t] == 1:
                metrics[t, M_SEED1] = 1
    alive = np.empty(64, dtype=np.int32)
    for s in range(64):
        a = fx_slot[s, 0]
        b = fx_slot[s, 1]
        if b < 0:
            alive[s] = a
            if a >= 0:
                line[a] = fx_line[a]
            continue
        m = _pinned(a, b, pa, pb, prow, 0, n_np, margin)
        if np.isnan(m):
            m = _play(a, b, 0, strength, hca, sigma)
        w = a if m > 0 else b
        l = b if m > 0 else a
        alive[s] = w
        line[w] = fx_line[w]
        ncaa_round[l] = 0
        if nlog_n[0] < nlog.shape[0]:
            j = nlog_n[0]
            nlog[j, 0] = 0
            nlog[j, 1] = w
            nlog[j, 2] = l
            nlog[j, 3] = int(round(abs(m)))
            nlog_n[0] = j + 1
    n_alive = 64
    rnd = 1
    while n_alive > 1:
        for k in range(n_alive // 2):
            a = alive[2 * k]
            b = alive[2 * k + 1]
            m = _pinned(a, b, pa, pb, prow, 0, n_np, margin)
            if np.isnan(m):
                m = _play(a, b, 0, strength, hca, sigma)
            w = a if m > 0 else b
            l = b if m > 0 else a
            if nlog_n[0] < nlog.shape[0]:
                j = nlog_n[0]
                nlog[j, 0] = rnd
                nlog[j, 1] = w
                nlog[j, 2] = l
                nlog[j, 3] = int(round(abs(m)))
                nlog_n[0] = j + 1
            ncaa_round[l] = rnd
            if rnd == 1:
                metrics[w, M_R32] = 1
            elif rnd == 2:
                metrics[w, M_S16] = 1
            elif rnd == 3:
                metrics[w, M_E8] = 1
            elif rnd == 4:
                metrics[w, M_F4] = 1
            elif rnd == 5:
                metrics[w, M_FINAL] = 1
            elif rnd == 6:
                metrics[w, M_TITLE] = 1
            alive[k] = w
        n_alive //= 2
        rnd += 1
    ncaa_round[alive[0]] = 7


@njit(cache=True)
def _season(n_teams, strength0, rating_sd, is_d1, eligible, conf_of,
            g_home, g_away, g_neutral, g_conf, g_done, g_margin,
            rem_idx, d1_idx,
            c_ptr, c_members, c_gptr, c_games, c_eptr, c_entries, c_nqual,
            c_hosted, c_champ_fixed, c_runner_fixed, dead, tb_steps,
            g_kind, cp_ptr, cp_a, cp_b, cp_row, np_a, np_b, np_row,
            fx_on, fx_slot, fx_line, fx_region, fx_bid,
            hca, sigma, cap, lam, n_iter, kappa, wab_sigma, bubble_rank,
            com_sd, n_field, n_or_auto, n_or_at,
            # outputs and scratch
            strength, margin, wins, losses, cw, cl, home_won,
            conf_seed, champ, runner, reg_champ,
            fit, deg, acc, wab, score, bid, line, region, or_team,
            ncaa_round, metrics, tlog, tlog_n, nlog, nlog_n):
    """One simulated season, start to finish, into the arrays passed in."""
    n_g = g_home.shape[0]
    n_conf = c_ptr.shape[0] - 1

    # 1. True strengths, drawn once for the season.
    for t in range(n_teams):
        strength[t] = strength0[t] + rating_sd[t] * np.random.standard_normal()
        wins[t] = 0
        losses[t] = 0
        cw[t] = 0
        cl[t] = 0
        conf_seed[t] = 0
        bid[t] = 0
        line[t] = 0
        region[t] = -1
        ncaa_round[t] = -1
        for m in range(metrics.shape[1]):
            metrics[t, m] = 0

    # 2. The regular season.
    for g in range(n_g):
        if g_done[g] == 1:
            margin[g] = g_margin[g]
    for k in range(rem_idx.shape[0]):
        g = rem_idx[k]
        home = 0 if g_neutral[g] == 1 else 1
        margin[g] = _play(g_home[g], g_away[g], home, strength, hca, sigma)
    for g in range(n_g):
        h = g_home[g]
        a = g_away[g]
        home_won[g] = 1 if margin[g] > 0 else 0
        # Records are the regular season's; tournament games only decide
        # who goes on.
        if g_kind[g] != 0:
            continue
        if margin[g] > 0:
            wins[h] += 1
            losses[a] += 1
            if g_conf[g] == 1:
                cw[h] += 1
                cl[a] += 1
        else:
            wins[a] += 1
            losses[h] += 1
            if g_conf[g] == 1:
                cw[a] += 1
                cl[h] += 1

    # 3. Standings, regular-season titles and conference tournaments. The
    #    tournament games join the season for the committee's rating.
    max_c = 0
    for c in range(n_conf):
        if c_ptr[c + 1] - c_ptr[c] > max_c:
            max_c = c_ptr[c + 1] - c_ptr[c]
    order = np.zeros(max_c, dtype=np.int32)
    pct = np.zeros(max_c, dtype=np.float64)
    res = np.zeros((max_c, max_c), dtype=np.int32)
    seeds = np.zeros(max_c, dtype=np.int32)
    tg_n = 0
    n_tg_max = tlog.shape[0] * tlog.shape[1]
    tgh = np.zeros(n_tg_max, dtype=np.int32)
    tga = np.zeros(n_tg_max, dtype=np.int32)
    tgm = np.zeros(n_tg_max, dtype=np.float64)
    tghome = np.zeros(n_tg_max, dtype=np.uint8)
    for c in range(n_conf):
        lo = c_ptr[c]
        n_m = c_ptr[c + 1] - lo
        members = c_members[lo:lo + n_m]
        champ[c] = -1
        runner[c] = -1
        if n_m < 2:
            continue
        _order_conference(members, n_m, cw, cl, strength0, c_games,
                          c_gptr[c], c_gptr[c + 1], g_home, g_away, home_won,
                          tb_steps, order, pct, res)
        best = pct[order[0]]
        for p in range(n_m):
            t = members[order[p]]
            conf_seed[t] = p + 1
            seeds[p] = t
            if p < 4:
                metrics[t, M_CONF_TOP4] = 1
            if abs(pct[order[p]] - best) <= 1e-12:
                metrics[t, M_REG] = 1
        reg_champ[c] = members[order[0]]
        n_q = min(c_nqual[c], n_m)
        ch, ru = _conf_tourney(seeds, n_q, c_entries[c_eptr[c]:c_eptr[c + 1]],
                               c_eptr[c + 1] - c_eptr[c], c_hosted[c], dead,
                               c_champ_fixed[c], c_runner_fixed[c], strength,
                               hca, sigma, tlog[c], tlog_n[c:c + 1],
                               cp_a, cp_b, cp_row, cp_ptr[c], cp_ptr[c + 1], margin)
        champ[c] = ch
        runner[c] = ru
        if ch >= 0:
            metrics[ch, M_AUTO] = 1
        for i in range(tlog_n[c]):
            if tlog[c, i, 3] < 0:
                continue          # played for real, already among the games
            w = tlog[c, i, 1]
            l = tlog[c, i, 2]
            tgh[tg_n] = w
            tga[tg_n] = l
            tgm[tg_n] = tlog[c, i, 3]
            tghome[tg_n] = 0
            tg_n += 1

    # Once the bracket is out, the committee is done: play the real one.
    if fx_on == 1:
        _fixed_bracket(fx_slot, fx_line, fx_region, fx_bid, np_a, np_b, np_row,
                       margin, strength, hca, sigma, bid, line, region,
                       ncaa_round, metrics, nlog, nlog_n)
        return

    # 4. The committee's view of the season: a margin rating and wins above
    #    bubble, over Division I games only: the regular season and the
    #    conference tournament games already played. The rest of those
    #    tournaments come in from their logs.
    n_fit = 0
    for g in range(n_g):
        if (is_d1[g_home[g]] == 1 and is_d1[g_away[g]] == 1
                and (g_kind[g] == 0 or (g_kind[g] == 1 and g_done[g] == 1))):
            n_fit += 1
    gh = np.zeros(n_fit + tg_n, dtype=np.int32)
    ga = np.zeros(n_fit + tg_n, dtype=np.int32)
    gm = np.zeros(n_fit + tg_n, dtype=np.float64)
    gho = np.zeros(n_fit + tg_n, dtype=np.uint8)
    k = 0
    for g in range(n_g):
        if (is_d1[g_home[g]] == 1 and is_d1[g_away[g]] == 1
                and (g_kind[g] == 0 or (g_kind[g] == 1 and g_done[g] == 1))):
            gh[k] = g_home[g]
            ga[k] = g_away[g]
            gm[k] = margin[g]
            gho[k] = 0 if g_neutral[g] == 1 else 1
            k += 1
    for i in range(tg_n):
        gh[k] = tgh[i]
        ga[k] = tga[i]
        gm[k] = tgm[i]
        gho[k] = tghome[i]
        k += 1
    _fit_rating(n_teams, is_d1, strength, k, gh, ga, gm, gho, hca, cap, lam,
                n_iter, fit, deg, acc)

    # The bubble team: the one at bubble_rank in the margin rating.
    n_d1 = d1_idx.shape[0]
    rk = np.empty(n_d1, dtype=np.float64)
    for i in range(n_d1):
        rk[i] = -fit[d1_idx[i]]
    srt = np.argsort(rk)
    bub = fit[d1_idx[srt[min(bubble_rank, n_d1 - 1)]]]
    for t in range(n_teams):
        wab[t] = 0.0
    for g in range(n_g):
        if g_kind[g] == 2 or (g_kind[g] == 1 and g_done[g] == 0):
            continue
        h = g_home[g]
        a = g_away[g]
        site = 0.0 if g_neutral[g] == 1 else hca
        # What a bubble team would expect in this game, on each side.
        if is_d1[h] == 1:
            opp = fit[a] if is_d1[a] == 1 else -25.0
            p = _ncdf((bub - opp + site) / wab_sigma)
            wab[h] += (1.0 if home_won[g] == 1 else 0.0) - p
        if is_d1[a] == 1:
            opp = fit[h] if is_d1[h] == 1 else -25.0
            p = _ncdf((bub - opp - site) / wab_sigma)
            wab[a] += (1.0 if home_won[g] == 0 else 0.0) - p
    for i in range(tg_n):
        w = tgh[i]
        l = tga[i]
        wab[w] += 1.0 - _ncdf((bub - fit[l]) / wab_sigma)
        wab[l] += 0.0 - _ncdf((bub - fit[w]) / wab_sigma)
    for t in range(n_teams):
        score[t] = (fit[t] + kappa * wab[t] + com_sd * np.random.standard_normal()
                    if is_d1[t] == 1 else -1e9)

    # 5. The field. A conference's bid goes to its tournament champion, or
    #    to the runner-up when the champion cannot play in the NCAA
    #    tournament.
    for c in range(n_conf):
        t = champ[c]
        if t < 0:
            continue
        if eligible[t] == 0:
            t = runner[c]
        if t >= 0 and eligible[t] == 1:
            bid[t] = 2
    n_auto = 0
    for t in range(n_teams):
        if bid[t] == 2:
            n_auto += 1
    n_at = n_field - n_auto
    cand = np.empty(n_d1, dtype=np.float64)
    for i in range(n_d1):
        t = d1_idx[i]
        cand[i] = -score[t] if (bid[t] == 0 and eligible[t] == 1) else 1e18
    srt = np.argsort(cand)
    for i in range(n_at):
        t = d1_idx[srt[i]]
        if cand[srt[i]] < 1e17:
            bid[t] = 1
    # Every team in, best first: the seed list.
    n_in = 0
    for t in range(n_teams):
        if bid[t] > 0:
            n_in += 1
    field = np.empty(n_in, dtype=np.int32)
    fsc = np.empty(n_in, dtype=np.float64)
    k = 0
    for t in range(n_teams):
        if bid[t] > 0:
            field[k] = t
            fsc[k] = -score[t]
            k += 1
    srt = np.argsort(fsc)
    field = field[srt]
    for i in range(n_in):
        t = field[i]
        metrics[t, M_FIELD] = 1
        if bid[t] == 1:
            metrics[t, M_ATLARGE] = 1

    # The opening round: the lowest-seeded automatic qualifiers play each
    # other, and so do the lowest-seeded at-large teams, in adjacent pairs.
    # Each game's winner takes one slot in the 64, at the better team's
    # place on the seed list.
    is_or = np.zeros(n_in, dtype=np.uint8)
    cnt = 0
    for i in range(n_in - 1, -1, -1):
        if bid[field[i]] == 2 and cnt < n_or_auto:
            is_or[i] = 1
            cnt += 1
    cnt = 0
    for i in range(n_in - 1, -1, -1):
        if bid[field[i]] == 1 and cnt < n_or_at:
            is_or[i] = 2
            cnt += 1
    slot_team = np.full(64, -1, dtype=np.int32)
    n_slot = 0
    or_n = 0
    pend = -1
    pend2 = -1
    for i in range(n_in):
        t = field[i]
        if is_or[i] == 0:
            if n_slot < 64:
                slot_team[n_slot] = t
                n_slot += 1
            continue
        # Pair this team with the next one of its kind down the list.
        if is_or[i] == 1:
            if pend < 0:
                pend = t
                continue
            a, b = pend, t
            pend = -1
        else:
            if pend2 < 0:
                pend2 = t
                continue
            a, b = pend2, t
            pend2 = -1
        m = _play(a, b, 0, strength, hca, sigma)
        w = a if m > 0 else b
        l = b if m > 0 else a
        or_team[2 * or_n] = w
        or_team[2 * or_n + 1] = l
        ncaa_round[l] = 0
        if nlog_n[0] < nlog.shape[0]:
            j = nlog_n[0]
            nlog[j, 0] = 0
            nlog[j, 1] = w
            nlog[j, 2] = l
            nlog[j, 3] = int(round(abs(m)))
            nlog_n[0] = j + 1
        or_n += 1
        if n_slot < 64:
            slot_team[n_slot] = w
            n_slot += 1
    # Lines of four down the list, snaked across the regions.
    for s in range(n_slot):
        t = slot_team[s]
        ln = s // 4
        pos = s % 4
        line[t] = ln + 1
        region[t] = pos if ln % 2 == 0 else 3 - pos
        if ln < 4:
            metrics[t, M_SEED4] = 1
        if ln == 0:
            metrics[t, M_SEED1] = 1

    # 6. The bracket. Each region in its standard order, then the regions
    #    paired so the best 1 seed's region meets the fourth best's.
    bracket = np.full(64, -1, dtype=np.int32)
    for s in range(n_slot):
        t = slot_team[s]
        rg = region[t]
        sd = line[t]
        for p in range(16):
            if REGION_ORDER[p] == sd:
                bracket[rg * 16 + p] = t
    # Region 0 plays region 3 in the semifinal, region 1 plays region 2.
    perm = np.array([0, 3, 1, 2], dtype=np.int32)
    alive = np.empty(64, dtype=np.int32)
    for q in range(4):
        for p in range(16):
            alive[q * 16 + p] = bracket[perm[q] * 16 + p]
    n_alive = 64
    rnd = 1
    while n_alive > 1:
        nxt = np.empty(n_alive // 2, dtype=np.int32)
        for k in range(n_alive // 2):
            a = alive[2 * k]
            b = alive[2 * k + 1]
            if a < 0 or b < 0:
                w = a if b < 0 else b
                l = -1
            else:
                m = _play(a, b, 0, strength, hca, sigma)
                w = a if m > 0 else b
                l = b if m > 0 else a
                if nlog_n[0] < nlog.shape[0]:
                    j = nlog_n[0]
                    nlog[j, 0] = rnd
                    nlog[j, 1] = w
                    nlog[j, 2] = l
                    nlog[j, 3] = int(round(abs(m)))
                    nlog_n[0] = j + 1
            nxt[k] = w
            if l >= 0:
                ncaa_round[l] = rnd
            if w >= 0:
                if rnd == 1:
                    metrics[w, M_R32] = 1
                elif rnd == 2:
                    metrics[w, M_S16] = 1
                elif rnd == 3:
                    metrics[w, M_E8] = 1
                elif rnd == 4:
                    metrics[w, M_F4] = 1
                elif rnd == 5:
                    metrics[w, M_FINAL] = 1
                elif rnd == 6:
                    metrics[w, M_TITLE] = 1
        alive[:n_alive // 2] = nxt
        n_alive //= 2
        rnd += 1
    if alive[0] >= 0:
        ncaa_round[alive[0]] = 7
    # A team in the round of 32 also counts as a winner of the round of 64,
    # and so on up; the flags above are set at each win, so nothing to add.


@njit(cache=True, parallel=True)
def simulate_batch(n_sims, sims_per_chunk, seed,
                   n_teams, strength0, rating_sd, is_d1, eligible, conf_of,
                   g_home, g_away, g_neutral, g_conf, g_done, g_margin,
                   rem_idx, d1_idx, window,
                   c_ptr, c_members, c_gptr, c_games, c_eptr, c_entries, c_nqual,
                   c_hosted, c_champ_fixed, c_runner_fixed, dead, tb_steps,
                   g_kind, cp_ptr, cp_a, cp_b, cp_row, np_a, np_b, np_row,
                   fx_on, fx_slot, fx_line, fx_region, fx_bid,
                   hca, sigma, cap, lam, n_iter, kappa, wab_sigma, bubble_rank,
                   com_sd, n_field, n_or_auto, n_or_at,
                   n_chunks, local_of, out_hw, out_metrics, out_rem,
                   h_wins, h_rec, h_line, h_cseed, h_final):
    """Simulate ``n_sims`` seasons.

    Per season: who won each game in ``window`` (out_hw), whether the home
    side won each remaining game (out_rem) and every Division I team's
    metrics (out_metrics). Histograms are kept per chunk so threads never
    write to the same place: regular-season wins, each metric by those
    wins, the bracket line (0 out, 1-16, 17 lost in the opening round), the
    conference seed, and each conference's final as (winner, loser), by
    the two teams' places in their conference's list (``local_of``).
    """
    n_g = g_home.shape[0]
    n_conf = c_ptr.shape[0] - 1
    n_d1 = d1_idx.shape[0]
    n_win = window.shape[0]
    n_rem = rem_idx.shape[0]
    for ch in prange(n_chunks):
        lo = ch * sims_per_chunk
        if lo >= n_sims:
            continue
        hi = min(n_sims, lo + sims_per_chunk)
        np.random.seed(seed + ch * 7919 + 1)
        strength = np.zeros(n_teams, dtype=np.float64)
        margin = np.zeros(n_g, dtype=np.float64)
        wins = np.zeros(n_teams, dtype=np.int32)
        losses = np.zeros(n_teams, dtype=np.int32)
        cw = np.zeros(n_teams, dtype=np.int32)
        cl = np.zeros(n_teams, dtype=np.int32)
        home_won = np.zeros(n_g, dtype=np.uint8)
        conf_seed = np.zeros(n_teams, dtype=np.int32)
        champ = np.zeros(n_conf, dtype=np.int32)
        runner = np.zeros(n_conf, dtype=np.int32)
        reg_champ = np.zeros(n_conf, dtype=np.int32)
        fit = np.zeros(n_teams, dtype=np.float64)
        deg = np.zeros(n_teams, dtype=np.float64)
        acc = np.zeros(n_teams, dtype=np.float64)
        wab = np.zeros(n_teams, dtype=np.float64)
        score = np.zeros(n_teams, dtype=np.float64)
        bid = np.zeros(n_teams, dtype=np.int32)
        line = np.zeros(n_teams, dtype=np.int32)
        region = np.zeros(n_teams, dtype=np.int32)
        or_team = np.zeros(n_or_auto + n_or_at + 2, dtype=np.int32)
        ncaa_round = np.zeros(n_teams, dtype=np.int32)
        metrics = np.zeros((n_teams, N_METRICS), dtype=np.uint8)
        tlog = np.zeros((n_conf, MAX_LOG, 4), dtype=np.int32)
        tlog_n = np.zeros(n_conf, dtype=np.int32)
        nlog = np.zeros((80, 4), dtype=np.int32)
        nlog_n = np.zeros(1, dtype=np.int32)
        for s in range(lo, hi):
            nlog_n[0] = 0
            _season(n_teams, strength0, rating_sd, is_d1, eligible, conf_of,
                    g_home, g_away, g_neutral, g_conf, g_done, g_margin,
                    rem_idx, d1_idx,
                    c_ptr, c_members, c_gptr, c_games, c_eptr, c_entries, c_nqual,
                    c_hosted, c_champ_fixed, c_runner_fixed, dead, tb_steps,
                    g_kind, cp_ptr, cp_a, cp_b, cp_row, np_a, np_b, np_row,
                    fx_on, fx_slot, fx_line, fx_region, fx_bid,
                    hca, sigma, cap, lam, n_iter, kappa, wab_sigma, bubble_rank,
                    com_sd, n_field, n_or_auto, n_or_at,
                    strength, margin, wins, losses, cw, cl, home_won,
                    conf_seed, champ, runner, reg_champ,
                    fit, deg, acc, wab, score, bid, line, region, or_team,
                    ncaa_round, metrics, tlog, tlog_n, nlog, nlog_n)
            for k in range(n_win):
                out_hw[s, k] = home_won[window[k]]
            for k in range(n_rem):
                out_rem[s, k] = home_won[rem_idx[k]]
            for i in range(n_d1):
                t = d1_idx[i]
                for m in range(N_METRICS):
                    out_metrics[s, m, i] = metrics[t, m]
                w = min(wins[t], h_wins.shape[2] - 1)
                h_wins[ch, i, w] += 1
                for m in range(N_METRICS):
                    if metrics[t, m] == 1:
                        h_rec[ch, i, w, m] += 1
                if metrics[t, M_FIELD] == 1:
                    h_line[ch, i, line[t] if line[t] > 0 else 17] += 1
                else:
                    h_line[ch, i, 0] += 1
                cs = min(conf_seed[t], h_cseed.shape[2] - 1)
                h_cseed[ch, i, cs] += 1
            for c in range(n_conf):
                a = champ[c]
                b = runner[c]
                if a >= 0 and b >= 0:
                    h_final[ch, c, local_of[a], local_of[b]] += 1


@njit(cache=True)
def seed_rng(seed):
    """Seed the kernel's own generator, which numpy's seed from Python does
    not reach."""
    np.random.seed(seed)
