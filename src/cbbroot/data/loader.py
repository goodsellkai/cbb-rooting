"""The one place that fetches. Everything else gets a SeasonState."""

from __future__ import annotations

import datetime as dt

from ..config import ModelParams
from . import espn
from .season import SeasonState, build_season, season_start


def default_year(today: dt.date | None = None) -> int:
    """The season a date belongs to, named for the year it ends in."""
    today = today or dt.date.today()
    return today.year + 1 if today.month >= 7 else today.year


def selection_sunday(year: int) -> dt.date:
    """The Sunday that falls on 11-17 March: 14 March 2027, 15 March 2026."""
    d = dt.date(year, 3, 11)
    while d.weekday() != 6:
        d += dt.timedelta(days=1)
    return d


def load_season(year: int | None = None, *, today: dt.date | None = None,
                force: bool = False, params: ModelParams | None = None) -> SeasonState:
    """Fetch the season and build it. ``force`` skips the cache."""
    today = today or dt.date.today()
    year = year or default_year(today)
    start = season_start(year)
    end = selection_sunday(year)
    # The NCAA tournament's games once it has started.
    if today > end:
        end = dt.date(year, 4, 7)
    confs = espn.conferences(year, force=force)
    games = espn.season_games(start, end, today=today, force=force)
    ratings = espn.bpi(year, force=force)
    try:
        polls = espn.polls(year, force=force)
    except espn.ESPNError:
        polls = {}
    state = build_season(year, confs, games, ratings, today=today, params=params)
    by_id = {t.espn_id: t.idx for t in state.teams}
    state.polls = {kind: {by_id[i]: r for i, r in p["ranks"].items() if i in by_id}
                   for kind, p in polls.items()}
    state.poll_weeks = {kind: p.get("week") for kind, p in polls.items()}
    missing = [t.school for t in state.d1_teams if t.bpi_rank == 0]
    if missing:
        state.notes.append(f"No BPI for {len(missing)} teams; they are rated at 0: "
                           + ", ".join(missing[:8]))
    return state
