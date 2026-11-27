"""Who has clinched a share of a conference's regular-season title, who is
out of it, and what each team still in it needs, from the results alone.

A share needs no tiebreaker: a team has clinched one when, losing every game
it has left, no other team can finish with a better conference record. It is
out when, winning every game it has left, some other team finishes ahead in
every way the rest can go; that is a question of whether the games left can
be shared out so nobody passes it, which a search over the games left
answers exactly.

The magic number is the usual one: the wins by the team and losses by its
closest pursuer that clinch a share, counting a game between the two once
each way.
"""

from __future__ import annotations

from collections import Counter, deque


def _place(k, free, owner, load, room):
    """Give game ``k`` a winner without any team passing its room, moving
    games already placed along a chain of teams if that makes space."""
    a, b = free[k]
    parent: dict = {a: None, b: None}
    queue = deque([a, b])
    while queue:
        u = queue.popleft()
        if load[u] < room[u]:
            load[u] += 1
            v = u
            while parent[v] is not None:
                x, moved = parent[v]
                owner[moved] = v
                v = x
            owner[k] = v
            return True
        for g2, o in list(owner.items()):
            if o != u:
                continue
            c, d = free[g2]
            y = d if c == u else c
            if y not in parent:
                parent[y] = (u, g2)
                queue.append(y)
    return False


def conference_race(state, conf) -> list[dict]:
    members = set(conf.team_idxs)
    wins, total = Counter(), Counter()
    left = []
    for g in state.games:
        if not g["conference_game"] or g["kind"] != "reg":
            continue
        h, a = g["home_idx"], g["away_idx"]
        if h not in members or a not in members:
            continue
        total[h] += 1
        total[a] += 1
        if g["status"] == 0:
            left.append((h, a))
        elif g["status"] == 1:
            wins[h] += 1
        else:
            wins[a] += 1
    if not any(wins.values()):
        return []
    rem = Counter()
    for h, a in left:
        rem[h] += 1
        rem[a] += 1

    def ahead(n_r, g_r, n_t, g_t):
        return n_r * g_t > n_t * g_r

    out = []
    for t in sorted(members):
        if not total[t]:
            continue
        others = [r for r in members if r != t and total[r]]
        # Clinched: losing all it has left, nobody can pass it.
        wt = wins[t]
        clinched = all(not ahead(wins[r] + rem[r], total[r], wt, total[t]) for r in others)
        # Out: winning all it has left, can the rest go with nobody passing?
        wt_best = wins[t] + rem[t]
        free = [(h, a) for h, a in left if t not in (h, a)]
        cap = {}
        possible = True
        for r in others:
            most = -1
            for x in range(len(free) + 1):
                if ahead(wins[r] + x, total[r], wt_best, total[t]):
                    break
                most = x
            if most < 0:
                possible = False
                break
            cap[r] = most
        if possible:
            owner, load = {}, Counter()
            possible = all(_place(k, free, owner, load, cap) for k in range(len(free)))
        status = "clinched" if clinched else ("out" if not possible else "alive")
        magic, chaser = None, None
        if status == "alive":
            best = max(others, key=lambda r: (wins[r] + rem[r]) - wins[t])
            magic = max(1, wins[best] + rem[best] - wins[t])
            chaser = best
        out.append({"idx": t, "wins": wins[t], "losses": total[t] - rem[t] - wins[t],
                    "left": rem[t], "status": status, "magic": magic, "chaser": chaser})
    order = {"clinched": 0, "alive": 1, "out": 2}
    out.sort(key=lambda m: (order[m["status"]], -m["wins"], m["losses"], m["magic"] or 0))
    return out
