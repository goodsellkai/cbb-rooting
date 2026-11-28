"""The season as the simulator sees it: teams, conferences, games, ratings.

``build_season`` turns what ``data.espn`` fetched into a ``SeasonState``, and
``SeasonState.kernel_inputs`` flattens it into numpy arrays once, so the
kernel never touches a Python object.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import re
import unicodedata
from dataclasses import dataclass, field

import numpy as np

from ..config import FINAL_FOUR, INELIGIBLE, ModelParams
from . import conference_rules as CR
from .espn import eastern_day

# ESPN's label for the NCAA tournament's games, with either apostrophe.
NCAA = re.compile(r"Men.s Basketball Championship")

# Game status.
TO_PLAY, HOME_WON, AWAY_WON = 0, 1, 2

# Kinds of game, as the kernel reads them.
KIND_CODE = {"reg": 0, "conf_tourney": 1, "ncaa": 2}

# NCAA tournament rounds as ESPN names them, 0 the opening round to 6 the
# title game. "First Four" was the opening round's name to 2026.
NCAA_ROUNDS = (("first four", 0), ("opening round", 0), ("1st round", 1),
               ("first round", 1), ("2nd round", 2), ("second round", 2),
               ("sweet 16", 3), ("sweet sixteen", 3), ("elite 8", 4),
               ("elite eight", 4), ("final four", 5), ("national semifinal", 5),
               ("national championship", 6))
REGION = re.compile(r"-\s*([A-Za-z ]+?) Region\b")
# Where each seed sits in a region, top to bottom. Must match the kernel's.
REGION_ORDER = (1, 16, 8, 9, 5, 12, 4, 13, 6, 11, 3, 14, 7, 10, 2, 15)


def ncaa_round(note: str) -> int:
    n = (note or "").lower()
    for key, r in NCAA_ROUNDS:
        if key in n:
            return r
    return -1


def ncaa_region(note: str) -> str | None:
    m = REGION.search(note or "")
    return m.group(1).strip() if m else None


def normalise_name(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


@dataclass
class TeamInfo:
    idx: int
    espn_id: str
    school: str
    name: str
    abbreviation: str
    conference: str | None
    conf_idx: int
    is_d1: bool
    eligible: bool
    rating: float
    offense: float = 0.0
    defense: float = 0.0
    bpi_rank: int = 0
    logo: str = ""
    color: str | None = None
    alt_color: str | None = None
    games_played: int = 0
    rating_sd: float = 0.0


@dataclass
class ConferenceInfo:
    idx: int
    name: str
    espn_name: str
    team_idxs: list[int]
    fmt: CR.Format

    @property
    def n_qualify(self) -> int:
        return sum(self.fmt.entries)


@dataclass
class KernelInputs:
    n_teams: int
    strength: np.ndarray
    rating_sd: np.ndarray
    is_d1: np.ndarray
    eligible: np.ndarray
    conf_of: np.ndarray
    local_of: np.ndarray
    d1_idx: np.ndarray
    g_home: np.ndarray
    g_away: np.ndarray
    g_neutral: np.ndarray
    g_conf: np.ndarray
    g_done: np.ndarray
    g_margin: np.ndarray
    rem_idx: np.ndarray
    window: np.ndarray
    c_ptr: np.ndarray
    c_members: np.ndarray
    c_gptr: np.ndarray
    c_games: np.ndarray
    c_eptr: np.ndarray
    c_entries: np.ndarray
    c_nqual: np.ndarray
    c_hosted: np.ndarray
    c_champ_fixed: np.ndarray
    c_runner_fixed: np.ndarray
    dead: np.ndarray
    tb_steps: np.ndarray
    game_of_row: list          # the SeasonState game dict behind each kernel row
    # Each row's kind (0 regular season, 1 conference tournament, 2 NCAA),
    # each conference's tournament games on the schedule and not yet played
    # (cp_*, by cp_ptr), and the NCAA tournament's games (np_*).
    g_kind: np.ndarray
    cp_ptr: np.ndarray
    cp_a: np.ndarray
    cp_b: np.ndarray
    cp_row: np.ndarray
    np_a: np.ndarray
    np_b: np.ndarray
    np_row: np.ndarray
    # The real bracket, once it is out (fx_on 1): its 64 places in playing
    # order, each a team or an opening-round pair, and each team's line,
    # region and bid (2 automatic, 1 at large).
    fx_on: int
    fx_slot: np.ndarray
    fx_line: np.ndarray
    fx_region: np.ndarray
    fx_bid: np.ndarray
    regions: tuple             # region names, in fx_region's order


@dataclass
class SeasonState:
    year: int
    start: dt.date
    today: dt.date
    teams: list[TeamInfo]
    conferences: list[ConferenceInfo]
    games: list[dict]
    params: ModelParams = field(default_factory=ModelParams)
    polls: dict = field(default_factory=dict)
    poll_weeks: dict = field(default_factory=dict)
    ratings_updated: str | None = None
    source: str = "ESPN"
    notes: list[str] = field(default_factory=list)

    # Teams

    @property
    def d1_teams(self) -> list[TeamInfo]:
        return [t for t in self.teams if t.is_d1]

    def team_by_name(self, name: str) -> TeamInfo | None:
        key = normalise_name(name)
        for t in self.teams:
            if normalise_name(t.school) == key or normalise_name(t.name) == key:
                return t
        return None

    def search_teams(self, query: str, limit: int = 12) -> list[TeamInfo]:
        q = normalise_name(query)
        hits = [t for t in self.d1_teams
                if q in normalise_name(t.school) or q in normalise_name(t.name)]
        hits.sort(key=lambda t: (not normalise_name(t.school).startswith(q), t.school))
        return hits[:limit]

    # Calendar

    def week_of(self, day: dt.date) -> int:
        return (day - self.start).days // 7 + 1

    def week_start(self, week: int) -> dt.date:
        return self.start + dt.timedelta(days=7 * (week - 1))

    def current_week(self) -> int:
        return max(1, self.week_of(self.today))

    def default_week(self) -> int:
        """The week whose games are next: this one while it has games left."""
        left = [g["week"] for g in self.games
                if g["status"] == TO_PLAY and g["kind"] == "reg"
                and g["week"] >= self.current_week()]
        return min(left) if left else self.current_week()

    # Games

    @property
    def remaining_games(self) -> list[dict]:
        return [g for g in self.games if g["status"] == TO_PLAY and g["kind"] == "reg"]

    @property
    def completed_games(self) -> list[dict]:
        return [g for g in self.games if g["status"] != TO_PLAY]

    def as_of(self, day: dt.date, known_until: dt.date | None = None) -> SeasonState:
        """The season as it stood on the morning of ``day``: every game from
        then on unplayed, and tournament games after ``known_until`` left
        out, since who plays in them was not yet settled. The ratings stay
        as they are."""
        cut = day.isoformat()
        last = known_until.isoformat() if known_until else None
        games = []
        for g in self.games:
            # The bracket's first games are known from Selection Sunday on.
            if (last and g["kind"] != "reg" and g["day"] > last
                    and not (g["kind"] == "ncaa" and 0 <= ncaa_round(g["notes"]) <= 1)):
                continue
            if g["status"] != TO_PLAY and g["day"] >= cut:
                g = dict(g, status=TO_PLAY, completed=False,
                         home_points=None, away_points=None)
            games.append(g)
        return dataclasses.replace(self, games=games, today=day)

    def kernel_inputs(self, window_weeks: tuple[int, ...] = (),
                      window_days: tuple[str, ...] = ()) -> KernelInputs:
        """The arrays the kernel reads. ``window_weeks`` are the weeks whose
        games get a rooting guide; every other remaining game is still
        simulated, but only its winner is kept."""
        p = self.params
        n = len(self.teams)
        strength = np.array([t.rating for t in self.teams], dtype=np.float64)
        rating_sd = np.array([t.rating_sd for t in self.teams], dtype=np.float64)
        is_d1 = np.array([t.is_d1 for t in self.teams], dtype=np.uint8)
        eligible = np.array([t.is_d1 and t.eligible for t in self.teams], dtype=np.uint8)
        conf_of = np.array([t.conf_idx for t in self.teams], dtype=np.int32)
        d1_idx = np.array([t.idx for t in sorted(self.d1_teams, key=lambda t: t.school)],
                          dtype=np.int32)

        # The regular season, and every tournament game with both teams
        # known: played ones for their results, scheduled ones so the
        # rooting guide can split on them. Tournament games count in the
        # committee's sheets but not in the standings or a team's record.
        rows = [g for g in self.games if g["kind"] in KIND_CODE]
        g_kind = np.array([KIND_CODE[g["kind"]] for g in rows], dtype=np.uint8)
        g_home = np.array([g["home_idx"] for g in rows], dtype=np.int32)
        g_away = np.array([g["away_idx"] for g in rows], dtype=np.int32)
        g_neutral = np.array([g["neutral"] for g in rows], dtype=np.uint8)
        g_conf = np.array([g["kind"] == "reg" and g["conference_game"] for g in rows],
                          dtype=np.uint8)
        g_done = np.array([g["status"] != TO_PLAY for g in rows], dtype=np.uint8)
        g_margin = np.array([(g["home_points"] - g["away_points"]) if g["status"] != TO_PLAY
                             else 0.0 for g in rows], dtype=np.float64)
        rem_idx = np.array([i for i, g in enumerate(rows) if g["status"] == TO_PLAY],
                           dtype=np.int32)
        window = np.array([i for i, g in enumerate(rows)
                           if g["status"] == TO_PLAY
                           and (g["week"] in window_weeks or g["day"] in window_days)],
                          dtype=np.int32)

        local_of = np.full(n, -1, dtype=np.int32)
        c_ptr, c_members, c_gptr, c_games = [0], [], [0], []
        c_eptr, c_entries, c_nqual, c_hosted = [0], [], [], []
        cp_ptr, cp_a, cp_b, cp_row = [0], [], [], []
        champ_fixed, runner_fixed = [], []
        dead = np.zeros(n, dtype=np.uint8)
        for c in self.conferences:
            members = sorted(c.team_idxs)
            for j, t in enumerate(members):
                local_of[t] = j
            c_members += members
            c_ptr.append(len(c_members))
            mset = set(members)
            c_games += [i for i, g in enumerate(rows)
                        if g_conf[i] and g["home_idx"] in mset and g["away_idx"] in mset]
            c_gptr.append(len(c_games))
            entries = list(c.fmt.entries)
            c_entries += entries
            c_eptr.append(len(c_entries))
            c_nqual.append(sum(entries))
            c_hosted.append(sum(1 << r for r in c.fmt.hosted))
            # A tournament already decided, or under way.
            played = [g for g in self.games if g["kind"] == "conf_tourney"
                      and g["status"] != TO_PLAY and g["home_idx"] in mset]
            final = [g for g in played if g.get("round") == "final"]
            if final:
                g = final[-1]
                w, l = ((g["home_idx"], g["away_idx"]) if g["status"] == HOME_WON
                        else (g["away_idx"], g["home_idx"]))
                champ_fixed.append(w)
                runner_fixed.append(l)
            else:
                champ_fixed.append(-1)
                runner_fixed.append(-1)
                for g in played:
                    dead[g["away_idx"] if g["status"] == HOME_WON else g["home_idx"]] = 1
            # Its games on the schedule, which the tournament plays as drawn.
            for i, g in enumerate(rows):
                if (g_kind[i] == 1 and g["status"] == TO_PLAY
                        and g["home_idx"] in mset and g["away_idx"] in mset):
                    cp_a.append(g["home_idx"])
                    cp_b.append(g["away_idx"])
                    cp_row.append(i)
            cp_ptr.append(len(cp_a))

        ncaa_rows = [i for i in range(len(rows)) if g_kind[i] == 2]
        fx = self.ncaa_bracket(champ_fixed, runner_fixed)
        i32 = lambda x: np.array(x, dtype=np.int32)

        return KernelInputs(
            n_teams=n, strength=strength, rating_sd=rating_sd, is_d1=is_d1,
            eligible=eligible, conf_of=conf_of, local_of=local_of, d1_idx=d1_idx,
            g_home=g_home, g_away=g_away, g_neutral=g_neutral, g_conf=g_conf,
            g_done=g_done, g_margin=g_margin, rem_idx=rem_idx, window=window,
            c_ptr=np.array(c_ptr, dtype=np.int32),
            c_members=np.array(c_members, dtype=np.int32),
            c_gptr=np.array(c_gptr, dtype=np.int32),
            c_games=np.array(c_games, dtype=np.int32),
            c_eptr=np.array(c_eptr, dtype=np.int32),
            c_entries=np.array(c_entries, dtype=np.int32),
            c_nqual=np.array(c_nqual, dtype=np.int32),
            c_hosted=np.array(c_hosted, dtype=np.int64),
            c_champ_fixed=np.array(champ_fixed, dtype=np.int32),
            c_runner_fixed=np.array(runner_fixed, dtype=np.int32),
            dead=dead, tb_steps=np.array(CR.TIEBREAK, dtype=np.int8),
            game_of_row=rows, g_kind=g_kind,
            cp_ptr=i32(cp_ptr), cp_a=i32(cp_a), cp_b=i32(cp_b), cp_row=i32(cp_row),
            np_a=i32([rows[i]["home_idx"] for i in ncaa_rows]),
            np_b=i32([rows[i]["away_idx"] for i in ncaa_rows]),
            np_row=i32(ncaa_rows),
            fx_on=1 if fx else 0,
            fx_slot=fx["slot"] if fx else np.full((64, 2), -1, dtype=np.int32),
            fx_line=fx["line"] if fx else np.zeros(n, dtype=np.int32),
            fx_region=fx["region"] if fx else np.full(n, -1, dtype=np.int32),
            fx_bid=fx["bid"] if fx else np.zeros(n, dtype=np.uint8),
            regions=fx["regions"] if fx else ())

    def ncaa_bracket(self, champ_fixed=(), runner_fixed=()) -> dict | None:
        """The real bracket, once ESPN has every first-round game: each
        region's 16 lines, an opening-round pair where one is still to be
        settled, and which regions meet in the national semifinals. None
        until all four regions are whole."""
        games = [g for g in self.games if g["kind"] == "ncaa"]
        slots: dict[tuple[str, int], list[int]] = {}
        pairs: dict[tuple[str, int], list[int]] = {}
        for g in games:
            r, reg = ncaa_round(g["notes"]), ncaa_region(g["notes"])
            if reg is None or r not in (0, 1):
                continue
            for side in ("home", "away"):
                seed = g.get(f"{side}_seed")
                if not seed or not 1 <= int(seed) <= 16:
                    continue
                key = (reg, int(seed))
                if r == 0:
                    pairs.setdefault(key, [])
                    if g[f"{side}_idx"] not in pairs[key]:
                        pairs[key].append(g[f"{side}_idx"])
                else:
                    slots[key] = [g[f"{side}_idx"]]
        slots.update({k: v for k, v in pairs.items() if len(v) == 2})
        names = sorted({k[0] for k in slots})
        if len(names) != 4 or any((reg, s) not in slots for reg in names for s in range(1, 17)):
            return None

        region_of = {t: reg for (reg, _), ts in slots.items() for t in ts}
        # Which regions meet: from the national semifinals once they are set,
        # else as named in config, else the best 1 seed's region against the
        # worst's, which is how the committee pairs them.
        semis = []
        for g in games:
            if ncaa_round(g["notes"]) == 5:
                a, b = region_of.get(g["home_idx"]), region_of.get(g["away_idx"])
                if a and b and a != b:
                    semis.append((a, b))
        if len(semis) < 2:
            named = FINAL_FOUR.get(self.year)
            if named and {r for p in named for r in p} == set(names):
                semis = [tuple(p) for p in named]
        if len(semis) < 2:
            top = sorted(names, key=lambda reg: -self.teams[slots[(reg, 1)][0]].rating)
            semis = [(top[0], top[3]), (top[1], top[2])]
        order = [semis[0][0], semis[0][1], semis[1][0], semis[1][1]]
        if sorted(order) != names:
            return None

        n = len(self.teams)
        slot = np.full((64, 2), -1, dtype=np.int32)
        line = np.zeros(n, dtype=np.int32)
        region = np.full(n, -1, dtype=np.int32)
        for q, reg in enumerate(order):
            for p, seed in enumerate(REGION_ORDER):
                ts = slots[(reg, seed)]
                for k, t in enumerate(ts[:2]):
                    slot[16 * q + p, k] = t
                    line[t] = seed
                    region[t] = q
        # Automatic bids: each conference's champion, or its runner-up when
        # the champion cannot play in the tournament.
        bid = np.zeros(n, dtype=np.uint8)
        auto = set()
        for ch, ru in zip(champ_fixed, runner_fixed):
            if ch >= 0:
                auto.add(ch if self.teams[ch].eligible else ru)
        for t in range(n):
            if line[t] > 0:
                bid[t] = 2 if t in auto else 1
        return {"slot": slot, "line": line, "region": region, "bid": bid,
                "regions": tuple(order)}


def season_start(year: int) -> dt.date:
    """The Monday of opening week, the first Monday of November."""
    d = dt.date(year - 1, 11, 1)
    while d.weekday() != 0:
        d += dt.timedelta(days=1)
    return d


def _round(note: str) -> str:
    n = note.lower()
    if "final" in n and "semi" not in n and "quarter" not in n:
        return "final"
    return "earlier"


def build_season(year: int, conferences: list[dict], games: list[dict], bpi: dict,
                 polls: dict | None = None, *, today: dt.date | None = None,
                 params: ModelParams | None = None) -> SeasonState:
    """Put the fetched pieces together."""
    params = params or ModelParams()
    today = today or dt.date.today()
    ineligible = INELIGIBLE.get(year, set())
    ratings = bpi.get("teams", {})

    teams: list[TeamInfo] = []
    by_id: dict[str, int] = {}
    confs: list[ConferenceInfo] = []
    # The power index carries no colours; every scoreboard game carries both
    # teams'.
    side_color: dict[str, str] = {}
    for g in games:
        for side in (g["home"], g["away"]):
            if side.get("color"):
                side_color[side["id"]] = side["color"]
    for c in sorted(conferences, key=lambda c: CR.short_name(c["name"])):
        name = CR.short_name(c["name"])
        ci = len(confs)
        idxs = []
        for t in c["teams"]:
            r = ratings.get(t["id"], {})
            idx = len(teams)
            teams.append(TeamInfo(
                idx=idx, espn_id=t["id"], school=t["school"], name=t["name"] or t["school"],
                abbreviation=t.get("abbr") or "", conference=name, conf_idx=ci, is_d1=True,
                eligible=t["school"] not in ineligible,
                rating=float(r.get("bpi", 0.0)), offense=float(r.get("offense", 0.0)),
                defense=float(r.get("defense", 0.0)), bpi_rank=int(r.get("rank", 0)),
                logo=r.get("logo") or t.get("logo") or "",
                color=("#" + (r.get("color") or side_color[t["id"]])
                       if (r.get("color") or side_color.get(t["id"])) else None),
                alt_color=("#" + r["alt_color"]) if r.get("alt_color") else None))
            by_id[t["id"]] = idx
            idxs.append(idx)
        confs.append(ConferenceInfo(idx=ci, name=name, espn_name=c["name"], team_idxs=idxs,
                                    fmt=CR.tournament_format(name, len(idxs))))

    def team_for(side: dict) -> int:
        tid = side["id"]
        if tid in by_id:
            return by_id[tid]
        # A side from outside Division I: an opponent with an assumed rating.
        idx = len(teams)
        teams.append(TeamInfo(
            idx=idx, espn_id=tid, school=side.get("school") or "?",
            name=side.get("name") or side.get("school") or "?",
            abbreviation=side.get("abbr") or "", conference=None, conf_idx=-1,
            is_d1=False, eligible=False, rating=params.non_d1_rating,
            logo=side.get("logo") or "",
            color=("#" + side["color"]) if side.get("color") else None))
        by_id[tid] = idx
        return idx

    start = season_start(year)
    out_games = []
    for g in sorted(games, key=lambda g: (g["date"] or "", g["id"])):
        if not g["home"]["id"].isdigit() or not g["away"]["id"].isdigit():
            continue                  # a bracket slot not yet filled
        day = eastern_day(g["date"])
        if g["season_type"] == 3:
            kind = "ncaa" if NCAA.search(g["note"]) else "post"
        elif g["kind"] == "TRNMNT" and g["conference"] and day.month in (2, 3) and day.day >= (20 if day.month == 2 else 1):
            # In-season events in November are labelled tournaments too.
            kind = "conf_tourney"
        else:
            kind = "reg"
        if kind == "post":
            continue
        h, a = team_for(g["home"]), team_for(g["away"])
        hp, ap = g["home_points"], g["away_points"]
        done = g["completed"] and hp is not None and ap is not None and hp != ap
        status = (HOME_WON if hp > ap else AWAY_WON) if done else TO_PLAY
        same_conf = (teams[h].conf_idx >= 0 and teams[h].conf_idx == teams[a].conf_idx)
        out_games.append({
            "game_id": g["id"], "start_date": g["date"], "day": day.isoformat(),
            "week": max(1, (day - start).days // 7 + 1),
            "home_idx": h, "away_idx": a,
            "home": teams[h].school, "away": teams[a].school,
            "neutral": g["neutral"],
            # ESPN's flag, but only between two members of one conference,
            # and not at an early-season event: ESPN flags two Big 12 teams
            # meeting at the Players Era as a conference game, and the Big 12
            # does not count it.
            "conference_game": (bool(g["conference"]) and same_conf
                                and (kind != "reg" or g["kind"] != "TRNMNT")),
            "completed": done, "status": status,
            "home_points": hp if done else None, "away_points": ap if done else None,
            "kind": kind, "notes": g["note"], "round": _round(g["note"]) if kind != "reg" else "",
            "broadcast": g["broadcast"], "time_set": g["time_set"],
            "line": g.get("line"), "home_seed": g.get("home_seed"),
            "away_seed": g.get("away_seed"), "pwin_home": float("nan"),
        })

    played = {}
    for g in out_games:
        if g["status"] != TO_PLAY and g["kind"] == "reg":
            played[g["home_idx"]] = played.get(g["home_idx"], 0) + 1
            played[g["away_idx"]] = played.get(g["away_idx"], 0) + 1
    for t in teams:
        t.games_played = played.get(t.idx, 0)
        t.rating_sd = params.team_error(t.games_played) if t.is_d1 else 3.0

    state = SeasonState(year=year, start=start, today=today, teams=teams,
                        conferences=confs, games=out_games, params=params,
                        polls=polls or {}, ratings_updated=bpi.get("updated"))
    set_win_probabilities(state)
    return state


def set_win_probabilities(state: SeasonState) -> None:
    """Each remaining game's home win chance under the model, averaged over
    both teams' rating error."""
    from scipy.stats import norm
    p = state.params
    for g in state.games:
        h, a = state.teams[g["home_idx"]], state.teams[g["away_idx"]]
        mu = h.rating - a.rating + (0.0 if g["neutral"] else p.hca)
        sd = (p.sigma ** 2 + h.rating_sd ** 2 + a.rating_sd ** 2) ** 0.5
        g["pwin_home"] = float(norm.cdf(mu / sd))
        g["spread_model"] = round(mu, 1)


def replace(state: SeasonState, **changes) -> SeasonState:
    return dataclasses.replace(state, **changes)
