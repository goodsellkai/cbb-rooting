"""Each conference's name on the site, its tournament format and its
tiebreakers.

The formats are 2026's, rebuilt from that March's results by
``tools/formats.py``: how many teams start each round, worst seeds first, and
which rounds are played at the better seed's gym. A conference whose
membership changed for 2026-27 keeps the shape of its old bracket where it
had byes for its top seeds, with the first round sized to fit; one with every
team in a plain bracket, and the new Pac-12 and United Athletic, get the
standard bracket, byes for the top seeds until the field is a power of two.

Seeds come from conference winning percentage. Conferences word their
tiebreakers differently but nearly all start with head-to-head and then the
record against the teams highest in the standings, and the model uses that
order for all of them, with the rating standing in for whatever comes last.
"""

from __future__ import annotations

from dataclasses import dataclass

# Tiebreak steps. The kernel reads these numbers.
END = 0
H2H = 1
NEXT = 3
RATING = 7
TIEBREAK = (H2H, NEXT, RATING)

# ESPN's conference names, as the site writes them.
SHORT = {
    "America East Conference": "America East",
    "American Conference": "American",
    "Atlantic 10 Conference": "Atlantic 10",
    "Atlantic Coast Conference": "ACC",
    "Atlantic Sun Conference": "ASUN",
    "Big 12 Conference": "Big 12",
    "Big East Conference": "Big East",
    "Big Sky Conference": "Big Sky",
    "Big South Conference": "Big South",
    "Big Ten Conference": "Big Ten",
    "Big West Conference": "Big West",
    "Coastal Athletic Association": "CAA",
    "Conference USA": "Conference USA",
    "Horizon League": "Horizon",
    "Ivy League": "Ivy League",
    "Metro Conference": "Metro",
    "Mid-American Conference": "MAC",
    "Mid-Eastern Athletic Conference": "MEAC",
    "Missouri Valley Conference": "Missouri Valley",
    "Mountain West Conference": "Mountain West",
    "Northeast Conference": "NEC",
    "Ohio Valley Conference": "OVC",
    "Pac-12 Conference": "Pac-12",
    "Patriot League": "Patriot",
    "Southeastern Conference": "SEC",
    "Southern Conference": "SoCon",
    "Southland Conference": "Southland",
    "Southwestern Athletic Conference": "SWAC",
    "Summit League": "Summit League",
    "Sun Belt Conference": "Sun Belt",
    "United Athletic Conference": "UAC",
    "West Coast Conference": "WCC",
}

# The conferences counted among the six biggest, for display only.
POWER = {"ACC", "Big East", "Big Ten", "Big 12", "SEC"}


@dataclass(frozen=True)
class Format:
    entries: tuple[int, ...]      # teams starting each round, worst seeds first
    hosted: tuple[int, ...] = ()  # rounds at the better seed's gym
    estimated: bool = False       # sized to new membership, not as played


# Teams in, by round, as 2026 played them, and the rounds on campus.
_PLAYED = {
    "America East": Format((8,), (0, 1, 2)),
    "American": Format((4, 2, 2, 2)),
    "Atlantic 10": Format((4, 6, 4)),
    "ACC": Format((6, 5, 4)),
    "Big 12": Format((8, 4, 4)),
    "Big East": Format((6, 5)),
    "Big South": Format((2, 7)),
    "Big Ten": Format((4, 6, 4, 4)),
    "Big West": Format((4, 2, 2)),
    "CAA": Format((2, 7, 4)),
    "Conference USA": Format((4, 6)),
    "Ivy League": Format((4,)),
    "Metro": Format((4, 6)),
    "MAC": Format((8,)),
    "Missouri Valley": Format((6, 5)),
    "NEC": Format((8,), (0, 1, 2)),
    "OVC": Format((4, 2, 2)),
    "Patriot": Format((4, 6), (0, 1, 2, 3)),
    "SEC": Format((8, 4, 4)),
    "Southland": Format((4, 2, 2)),
    "SWAC": Format((4, 2, 6)),
    "Sun Belt": Format((4, 2, 2, 2, 2, 2)),
}

# Conferences that changed size for 2026-27 and kept a bracket shape: the
# West Coast's step ladder, two teams fewer, starts its bottom four a round
# later.
_RESHAPED = {
    "WCC": Format((4, 2, 2, 2), estimated=True),
    "Horizon": Format((8, 4), (0,), estimated=True),
}


def standard(n: int) -> tuple[int, ...]:
    """Every team in one bracket, the top seeds given byes until the field
    is a power of two: 11 teams start 6 in the first round and 5 in the
    second."""
    if n <= 1:
        return (n,)
    p = 1
    while p * 2 <= n:
        p *= 2
    if p == n:
        return (n,)
    first = 2 * (n - p)
    return (first, n - first)


def valid(entries) -> bool:
    """Whether a format pairs off evenly every round down to one team."""
    alive = 0
    for e in entries:
        alive += e
        if alive % 2:
            return False
        alive //= 2
    while alive > 1:
        if alive % 2:
            return False
        alive //= 2
    return alive == 1


def tournament_format(conference: str, members: int) -> Format:
    """How ``conference`` plays its tournament this season."""
    for table in (_RESHAPED, _PLAYED):
        f = table.get(conference)
        if f and sum(f.entries) <= members and valid(f.entries):
            return f
    return Format(standard(members), (), estimated=conference not in _PLAYED)


def short_name(espn_name: str | None) -> str:
    if not espn_name:
        return ""
    return SHORT.get(espn_name, espn_name.replace(" Conference", ""))
