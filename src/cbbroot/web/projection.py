"""The field if the season ended today.

The same sheets a simulated season is judged on, applied to the real results
so far: a capped margin rating and wins above bubble, then the committee's
seed list, the opening round and the bracket. Nothing is simulated and there
is no committee noise, so it is one fixed answer.

Early in the season a margin rating over a handful of games says little, so
each team's rating starts from BPI and the results move it as they come: BPI
counts as ``PRIOR_GAMES`` games against an average team. The automatic bids
go to the current conference leaders, by conference record and then by the
seed list.
"""

from __future__ import annotations

import numpy as np
from scipy.stats import norm

PRIOR_GAMES = 6.0


def project(state) -> dict:
    p = state.params
    d1 = [t for t in state.d1_teams]
    col = {t.idx: i for i, t in enumerate(d1)}
    n = len(d1)
    played = [g for g in state.games if g["status"] != 0 and g["kind"] in ("reg", "conf_tourney")]
    a = np.eye(n) * PRIOR_GAMES
    b = np.array([PRIOR_GAMES * t.rating for t in d1])
    for g in played:
        h, w = col.get(g["home_idx"]), col.get(g["away_idx"])
        if h is None or w is None:
            continue
        m = g["home_points"] - g["away_points"] - (0.0 if g["neutral"] else p.hca)
        m = max(-p.margin_cap, min(p.margin_cap, m))
        a[h, h] += 1
        a[w, w] += 1
        a[h, w] -= 1
        a[w, h] -= 1
        b[h] += m
        b[w] -= m
    r = np.linalg.solve(a, b)
    r -= r.mean()
    rating = {t.idx: float(r[i]) for i, t in enumerate(d1)}
    bub = sorted(r, reverse=True)[min(p.bubble_rank, n - 1)]
    wab = {t.idx: 0.0 for t in d1}
    record = {t.idx: [0, 0, 0, 0] for t in d1}       # wins, losses, conference wins, losses
    for g in played:
        hi, ai = g["home_idx"], g["away_idx"]
        site = 0.0 if g["neutral"] else p.hca
        hw = g["status"] == 1
        for me, opp, home_side, won in ((hi, ai, 1, hw), (ai, hi, -1, not hw)):
            if me not in wab:
                continue
            ro = rating.get(opp, p.non_d1_rating)
            wab[me] += won - norm.cdf((bub - ro + home_side * site) / p.wab_sigma)
            record[me][0 if won else 1] += 1
            if g["conference_game"]:
                record[me][2 if won else 3] += 1
    score = {t: rating[t] + p.wab_points * wab[t] for t in rating}

    leaders = {}
    for c in state.conferences:
        def key(t):
            cw, cl = record[t][2], record[t][3]
            return (-(cw / (cw + cl)) if cw + cl else 0.0, -score[t])
        best = sorted((t for t in c.team_idxs if state.teams[t].eligible), key=key)
        if best:
            leaders[c.name] = best[0]
    auto = set(leaders.values())
    n_at = p.field_size - len(auto)
    pool = sorted((t for t in score if t not in auto and state.teams[t].eligible),
                  key=lambda t: -score[t])
    at_large = pool[:n_at]
    out = pool[n_at:n_at + 8]
    field = sorted(auto | set(at_large), key=lambda t: -score[t])

    # The opening round, the 64 and the regions, as the kernel does them.
    opening = set()
    for kind, k in ((auto, p.opening_auto), (set(at_large), p.opening_at_large)):
        opening |= set([t for t in field if t in kind][-k:])
    slots, pairs, pend = [], [], {}
    for t in field:
        if t not in opening:
            slots.append([t])
            continue
        kind = "auto" if t in auto else "at"
        if kind in pend:
            pair = [pend.pop(kind), t]
            pairs.append(pair)
            slots.append(pair)
        else:
            pend[kind] = t
    entries = []
    for s, slot in enumerate(slots[:64]):
        line = s // 4 + 1
        pos = s % 4
        region = pos if (line - 1) % 2 == 0 else 3 - pos
        for t in slot:
            entries.append({"idx": t, "line": line, "region": region,
                            "overall": field.index(t) + 1,
                            "bid": "auto" if t in auto else "at_large",
                            "opening": t in opening, "score": round(score[t], 2),
                            "rating": round(rating[t], 2), "wab": round(wab[t], 2),
                            "record": record[t][:2], "conf_record": record[t][2:]})
    last_in = [t for t in at_large][-4:]
    byes = [t for t in at_large if t not in opening][-4:]
    return {"entries": entries, "first_out": out[:4], "next_out": out[4:8],
            "last_in": last_in, "last_byes": byes, "leaders": leaders,
            "games_counted": len(played)}


def project_fixed(state, ki) -> dict:
    """The real field, once the bracket is out, in the projection's shape."""
    record = {t.idx: [0, 0, 0, 0] for t in state.d1_teams}
    for g in state.games:
        if g["status"] == 0 or g["kind"] != "reg":
            continue
        hw = g["status"] == 1
        for me, won in ((g["home_idx"], hw), (g["away_idx"], not hw)):
            if me in record:
                record[me][0 if won else 1] += 1
                if g["conference_game"]:
                    record[me][2 if won else 3] += 1
    entries = []
    for s in range(64):
        pair = [int(t) for t in ki.fx_slot[s] if t >= 0]
        for t in pair:
            entries.append({"idx": t, "line": int(ki.fx_line[t]), "region": int(ki.fx_region[t]),
                            "bid": "auto" if ki.fx_bid[t] == 2 else "at_large",
                            "opening": len(pair) == 2, "record": record[t][:2],
                            "conf_record": record[t][2:]})
    entries.sort(key=lambda en: (en["line"], en["region"]))
    for k, en in enumerate(entries, 1):
        en["overall"] = k
    return {"entries": entries, "first_out": [], "next_out": [], "last_in": [],
            "last_byes": [], "leaders": {}, "fixed": True, "regions": list(ki.regions),
            "games_counted": sum(1 for g in state.games if g["status"] != 0)}
