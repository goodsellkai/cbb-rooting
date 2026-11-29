"""The season as the pages read it, built from the published state.json.

Every page is written from the data files alone, in a full build and in a
republish alike, so the two cannot drift: what a republish can rebuild is
exactly what a build wrote. This is the stand-in a page is handed instead of
the simulator's SeasonState.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from ..data.conference_rules import Format


@dataclass
class Team:
    idx: int
    school: str
    name: str
    abbreviation: str
    conference: str | None
    is_d1: bool
    eligible: bool = True
    rating: float = 0.0
    bpi_rank: int = 0
    logo: str = ""
    color: str | None = None


@dataclass
class Conference:
    idx: int
    name: str
    team_idxs: list[int]
    fmt: Format


@dataclass
class Params:
    hca: float = 0.0
    sigma: float = 0.0
    rating_sd_start: float = 0.0
    margin_cap: float = 0.0
    wab_points: float = 0.0
    committee_sd: float = 0.0
    field_size: int = 76
    opening_auto: int = 12
    opening_at_large: int = 12


KINDS = {0: "reg", 1: "conf_tourney", 2: "ncaa"}


def _bracket(b: dict | None) -> dict | None:
    """JSON keeps a dict's keys as strings; the pages want team indices."""
    if not b:
        return None
    return {"regions": b["regions"], "slots": b["slots"],
            "line": {int(k): v for k, v in b["line"].items()},
            "bid": {int(k): v for k, v in b["bid"].items()}}


@dataclass
class SiteState:
    year: int
    today: dt.date
    start: dt.date
    teams: list[Team]
    conferences: list[Conference]
    games: list[dict]
    params: Params
    polls: dict = field(default_factory=dict)
    current: int = 1
    default: int = 1
    bracket: dict | None = None

    @classmethod
    def from_payload(cls, s: dict) -> "SiteState":
        teams: dict[int, Team] = {}
        for t in s["teams"]:
            teams[t["idx"]] = Team(idx=t["idx"], school=t["name"], name=t.get("full") or t["name"],
                                   abbreviation=t.get("abbr") or "", conference=t.get("conf"),
                                   is_d1=True, eligible=t.get("eligible", True),
                                   rating=t.get("rating") or 0.0, bpi_rank=t.get("bpi_rank") or 0,
                                   logo=t.get("logo") or "", color=t.get("color"))
        for i, (name, abbr) in s.get("others", {}).items():
            teams[int(i)] = Team(idx=int(i), school=name, name=name, abbreviation=abbr or "",
                                 conference=None, is_d1=False, eligible=False)
        n = max(teams) + 1
        ordered = [teams.get(i) or Team(idx=i, school="?", name="?", abbreviation="",
                                        conference=None, is_d1=False) for i in range(n)]
        confs = [Conference(idx=k, name=c["name"], team_idxs=c["teams"],
                            fmt=Format(tuple(c["entries"]), tuple(c.get("hosted") or ()),
                                       bool(c.get("estimated"))))
                 for k, c in enumerate(s["conferences"])]
        games = []
        for r in s["games"]:
            gid, day, week, h, a, neutral, conf, status, hp, ap, kind, ph, start, tv, time_set = r
            games.append({"game_id": gid, "day": day, "week": week, "home_idx": h, "away_idx": a,
                          "home": ordered[h].school, "away": ordered[a].school,
                          "neutral": bool(neutral), "conference_game": bool(conf),
                          "status": status, "home_points": hp, "away_points": ap,
                          "kind": KINDS.get(kind, "reg"),
                          "pwin_home": ph if ph is not None else float("nan"),
                          "start_date": start, "broadcast": tv, "time_set": bool(time_set)})
        weeks = s.get("weeks") or {}
        start = dt.date.fromisoformat(weeks["1"][0]) if "1" in weeks else dt.date.today()
        p = s.get("params") or {}
        return cls(year=s["year"], today=dt.date.fromisoformat(s["today"]), start=start,
                   teams=ordered, conferences=confs, games=games,
                   params=Params(**{k: v for k, v in p.items() if k in Params.__dataclass_fields__}),
                   polls={k: {int(i): r for i, r in v.items()} for k, v in (s.get("polls") or {}).items()},
                   current=s["current_week"], default=s["default_week"],
                   bracket=_bracket(s.get("bracket")))

    @property
    def d1_teams(self) -> list[Team]:
        return [t for t in self.teams if t.is_d1]

    def team_by_name(self, name: str):
        for t in self.teams:
            if t.school == name:
                return t
        return None

    def current_week(self) -> int:
        return self.current

    def default_week(self) -> int:
        return self.default

    def week_start(self, week: int) -> dt.date:
        return self.start + dt.timedelta(days=7 * (week - 1))
