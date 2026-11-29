"""The questions at the foot of each page, worded as people search them,
with answers written from the build's own numbers. A team's are in
``pages.team_questions``; these are every other page's.

Each function returns (question, answer) pairs. Answers may link teams;
``pages.faq_ld`` strips the tags for the structured data.
"""

from __future__ import annotations

import datetime as dt

from ..data.loader import selection_sunday
from .pages import SITE_NAME, e, format_text, pct, sims
from .payload import slug


def _name(t, depth: int) -> str:
    return f'<a href="{"../" * depth}team/{slug(t.school)}/">{e(t.school)}</a>'


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _by(state):
    return {t.idx: t for t in state.teams}


def _top(league, metric, n):
    return sorted(league, key=lambda r: -r["p"][metric])[:n]


def _title_race(state, league, n_sims, depth):
    by = _by(state)
    top = _top(league, "win_title", 3)
    rest = [f'{_name(by[r["idx"]], depth)} ({pct(r["p"]["win_title"])})' for r in top[1:]]
    return (f"{_name(by[top[0]['idx']], depth)} wins the national title in "
            f"{pct(top[0]['p']['win_title'])} of {sims(n_sims)} simulated seasons, ahead of "
            f"{_join(rest)}.")


def _one_seeds(state, proj, depth):
    by = _by(state)
    ones = sorted((en for en in proj["entries"] if en["line"] == 1), key=lambda en: en["overall"])
    return [_name(by[en["idx"]], depth) for en in ones]


def _selection(state):
    d = selection_sunday(state.year)
    return (f"Sunday, {d:%B} {d.day}, {d.year}. Until then the field here is the committee "
            f"model's, worked out again with every build; from that night it is the real bracket.")


def _field(state):
    p = state.params
    n_conf = len(state.conferences)
    opening = p.opening_auto + p.opening_at_large
    return (f"{p.field_size} teams. The {n_conf} conference tournament champions get automatic "
            f"bids and the committee picks {p.field_size - n_conf} more at large. The last "
            f"{p.opening_auto} automatic qualifiers and the last {p.opening_at_large} at-large "
            f"teams meet in an opening round, and its {opening // 2} winners join the other "
            f"{p.field_size - opening} in a 64-team bracket.")


def home(state, league, proj, n_sims):
    out = [(f"Who will win the {state.year} national championship?",
            _title_race(state, league, n_sims, 0))]
    if not proj.get("fixed"):
        out.append(("Who are the projected 1 seeds?",
                    f"If the season ended today: {_join(_one_seeds(state, proj, 0))}, in that "
                    f"order on the seed list. <a href=\"bracketology/\">The whole bracket</a>."))
    out.append((f"How many teams make the {state.year} NCAA tournament?", _field(state)))
    out.append((f"When is Selection Sunday {state.year}?", _selection(state)))
    out.append((f"How does the {SITE_NAME} pick the games to root for?",
                f"Every game left is played out {sims(n_sims)} times. For each one it compares "
                f"your team's chances in the seasons each side won. The side to root for is the "
                f"one whose win helps more, and the gap is what the game is worth to you."))
    return out


def bracketology(state, proj, league, n_sims):
    by = _by(state)
    if proj.get("fixed"):
        return [(f"Who are the 1 seeds in the {state.year} NCAA tournament?",
                 f"{_join(_one_seeds(state, proj, 1))}."),
                (f"Who will win the {state.year} NCAA tournament?",
                 _title_race(state, league, n_sims, 1))]
    confs: dict[str, int] = {}
    for en in proj["entries"]:
        confs[by[en["idx"]].conference] = confs.get(by[en["idx"]].conference, 0) + 1
    most = sorted(confs.items(), key=lambda x: (-x[1], x[0]))[:3]
    names = lambda ts: _join([_name(by[t], 1) for t in ts])
    return [
        ("Who are the projected 1 seeds?",
         f"{_join(_one_seeds(state, proj, 1))}, in that order on the seed list."),
        ("Who are the last four in and the first four out?",
         f"The last four in are {names(proj['last_in'])}. The first four out are "
         f"{names(proj['first_out'])}, and the next four {names(proj['next_out'])}."),
        ("Which conference gets the most NCAA tournament bids?",
         f"The {e(most[0][0])}, with {most[0][1]} teams in the projected field, then "
         f"{_join([f'the {e(c)} ({n})' for c, n in most[1:]])}."),
        ("How is this bracket picked and seeded?",
         "From the results so far, the way the committee reads them: a margin rating and "
         "wins above bubble, then the committee's own seeding rules. Run on 2024 to 2026, the "
         "model picked 105 of the 108 at-large teams the committee did, and its seeds were "
         "0.83 lines from the committee's on average."),
        (f"When is Selection Sunday {state.year}?", _selection(state)),
    ]


def bubble(state, proj, league):
    by = _by(state)
    if proj.get("fixed"):
        return []
    odds = {r["idx"]: r["p"]["make_field"] for r in league}
    names = lambda ts: _join([f"{_name(by[t], 1)} ({pct(odds.get(t))})" for t in ts])
    p = state.params
    n_conf = len(state.conferences)
    return [
        ("Who is on the bubble right now?",
         f"If the season ended today the last four in would be {names(proj['last_in'])}, and "
         f"the first four out {names(proj['first_out'])}. Each number is the team's chance of "
         f"making the field by Selection Sunday."),
        (f"How many at-large bids are there in {state.year}?",
         f"{p.field_size - n_conf}. The other {n_conf} places go to the conference tournament "
         f"champions. The last {p.opening_at_large} at-large teams play in the opening round."),
        ("What is the difference between an automatic bid and an at-large bid?",
         "A team that wins its conference tournament is in automatically, whatever its record. "
         "Every other place is an at-large bid, which the committee gives on the season's "
         "results. A bubble team usually needs an at-large bid."),
        (f"When is Selection Sunday {state.year}?", _selection(state)),
    ]


def predictions(state, league, n_sims):
    by = _by(state)
    f4 = _top(league, "reach_f4", 4)
    s16 = _top(league, "reach_s16", 5)
    return [
        (f"Who will win the {state.year} NCAA tournament?", _title_race(state, league, n_sims, 1)),
        ("Which teams are most likely to reach the Final Four?",
         _join([f'{_name(by[r["idx"]], 1)} ({pct(r["p"]["reach_f4"])})' for r in f4]) + "."),
        ("Which teams are most likely to make the Sweet 16?",
         _join([f'{_name(by[r["idx"]], 1)} ({pct(r["p"]["reach_s16"])})' for r in s16]) + "."),
        ("How are these predictions made?",
         f"The rest of the season is played out {sims(n_sims)} times, conference tournaments, "
         f"Selection Sunday and the bracket included. A team's chance of reaching a round is "
         f"how often it got there."),
    ]


def this_week(state, stakes):
    by = _by(state)
    week = state.default_week()
    games = sorted((s for s in stakes if s["game"]["week"] == week and s["game"]["status"] == 0),
                   key=lambda s: -s["places"])[:3]
    if not games:
        return []
    parts = []
    for s in games:
        g = s["game"]
        d = dt.date.fromisoformat(g["day"])
        at = "vs" if g["neutral"] else "at"
        parts.append(f'{_name(by[g["away_idx"]], 1)} {at} {_name(by[g["home_idx"]], 1)} on {d:%A}')
    return [
        ("What are the biggest college basketball games this week?",
         f"{_join(parts)}. They move the most places in the NCAA tournament field, counted "
         f"over every team that has something riding on them."),
        ("How is a game's importance measured?",
         "Each game is played in every simulated season. Its worth is how far the field's "
         "chances shift between the seasons each side won, summed over all 365 teams, so a "
         "game between two bubble teams can outrank a meeting of two certain 1 seeds."),
    ]


def conference(state, conf, rows):
    by = _by(state)
    if not rows:
        return []
    name = conf.name
    tourney = _top(rows, "win_conf_tourney", 3)
    season = _top(rows, "win_reg_season", 3)
    bids = sum(r["p"]["make_field"] for r in rows)
    likely = sum(1 for r in rows if r["p"]["make_field"] >= 0.5)
    bubble = [r for r in sorted(rows, key=lambda r: -r["p"]["make_field"])
              if 0.15 <= r["p"]["make_field"] <= 0.85]
    names = lambda rs, m: _join([f'{_name(by[r["idx"]], 2)} ({pct(r["p"][m])})' for r in rs])
    out = [
        (f"Who will win the {name} tournament?",
         f"{names(tourney, 'win_conf_tourney')}. The winner takes the {e(name)}'s automatic bid."),
        (f"Who will win the {name} regular season?",
         f"{names(season, 'win_reg_season')}, counting a share of the title."),
        (f"How many {name} teams will make the NCAA tournament?",
         f"{bids:.1f} on average across the simulated seasons, with {likely} "
         f"{'team' if likely == 1 else 'teams'} in the field more often than not."),
    ]
    if bubble:
        out.append((f"Who is on the bubble in the {name}?", names(bubble[:5], "make_field") + "."))
    out.append((f"How does the {name} tournament work?", e(format_text(conf))))
    return out
