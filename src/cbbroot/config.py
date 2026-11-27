"""Paths and model parameters."""

from __future__ import annotations

import math
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from dotenv import load_dotenv

PKG_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PKG_DIR.parent.parent
CACHE_DIR = Path(os.environ.get("CBBROOT_CACHE", PROJECT_DIR / "cache"))
RUNS_DIR = Path(os.environ.get("CBBROOT_RUNS", PROJECT_DIR / "runs"))

load_dotenv(PROJECT_DIR / ".env")


@dataclass
class ModelParams:
    """Game outcome and selection parameters.

    Home court and game noise come from ``python -m cbbroot.calibration``,
    which compares closing betting lines with results. BPI's error about a
    team comes from the same module, from how far BPI's spreads sit from the
    market's this season. The committee's weights come from
    ``python -m cbbroot.backtest``, which picks past fields and checks them
    against the real ones. None are re-fit from results during a season.
    """

    # Game outcome model. Home court is the average home margin in 2025-26's
    # 3,357 conference games on a home floor (se 0.23); game noise is how far
    # that season's 5,101 Division I results land from a season-long rating.
    hca: float = 2.54
    sigma: float = 10.90
    # BPI's error about one team for the rest of the season, drawn once per
    # simulated season. It shrinks as the season gives BPI results to go on:
    # from rating_sd_start before any games toward rating_sd_floor, by
    # rating_sd_games games played. build_season() sets each team's. BPI sat
    # 2.6 points a team from the market in this season's first week, which
    # bounds it from below; the start is set wider, since a rating misses a
    # season by more than it misses the market. Not yet measured against a
    # finished season with BPI kept day by day.
    rating_sd_start: float = 4.0
    rating_sd_floor: float = 2.0
    rating_sd_games: float = 12.0
    non_d1_rating: float = -25.0   # assumed BPI for teams outside Division I

    # The committee's sheets. A margin rating (what the NET is built from)
    # with margins capped at margin_cap and every rating pulled toward zero
    # as if each team had played fit_shrink more games against an average
    # one, plus wins above bubble against the team at bubble_rank (nine
    # places below the last at-large place, 0-based). A team's place on the
    # seed list is the rating plus wab_points for each win above bubble,
    # plus the committee's own judgment, committee_sd points. From
    # python -m cbbroot.backtest over 2024-26: 105 of 108 at-large teams
    # picked as the committee did, seed lines 0.83 off on average.
    margin_cap: float = 25.0
    fit_shrink: float = 1.0
    fit_iterations: int = 18
    bubble_rank: int = 53
    wab_sigma: float = 11.0
    wab_points: float = 1.75
    committee_sd: float = 1.8

    # The 2027 field: 76 teams, one automatic bid per conference and the
    # rest at-large. The 12 lowest-seeded automatic qualifiers and the 12
    # lowest-seeded at-large teams play the opening round.
    field_size: int = 76
    opening_auto: int = 12
    opening_at_large: int = 12

    # Source of the values above, for display
    calibration_n: int = 5101
    calibration_seasons: str = "2025-26"

    def team_error(self, games_played: int) -> float:
        """BPI's error about one team after ``games_played`` games."""
        g = max(0, games_played)
        start2, floor2 = self.rating_sd_start ** 2, self.rating_sd_floor ** 2
        return float(math.sqrt(floor2 + (start2 - floor2)
                               * math.exp(-g / self.rating_sd_games)))

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SimConfig:
    """How many seasons to simulate."""

    n_sims: int = 100_000
    batch_size: int = 10_000
    seed: int = 12345

    def to_dict(self) -> dict:
        return asdict(self)


# Teams still moving up to Division I, who can play in a conference
# tournament but not the NCAA tournament, by the season they cannot play in.
# Le Moyne finishes its move in time for 2027.
INELIGIBLE = {
    2027: {"Mercyhurst", "West Georgia", "New Haven"},
}

# Which regions meet in the national semifinals, by season, as the bracket
# announces it. Until the semifinals are on ESPN's schedule the site reads
# it from here, or failing that pairs the best 1 seed's region with the
# worst's, the committee's rule. 2026 is as played.
FINAL_FOUR = {
    2026: (("West", "Midwest"), ("East", "South")),
}

METRIC_NAMES = [
    "make_field",
    "at_large",
    "win_conf_tourney",
    "win_reg_season",
    "conf_top4",
    "top4_seed",
    "one_seed",
    "reach_r32",
    "reach_s16",
    "reach_e8",
    "reach_f4",
    "reach_final",
    "win_title",
]

METRIC_LABELS = {
    "make_field": "Make the NCAA tournament",
    "at_large": "Make it on an at-large bid",
    "win_conf_tourney": "Win the conference tournament",
    "win_reg_season": "Win or share the regular-season title",
    "conf_top4": "Top-4 seed in the conference tournament",
    "top4_seed": "Top-4 seed in the bracket",
    "one_seed": "A 1 seed",
    "reach_r32": "Win a game in the round of 64",
    "reach_s16": "Reach the Sweet 16",
    "reach_e8": "Reach the Elite Eight",
    "reach_f4": "Reach the Final Four",
    "reach_final": "Reach the title game",
    "win_title": "Win the national title",
}

# Metrics shown by default, in order.
DEFAULT_METRICS = [
    "make_field",
    "win_conf_tourney",
    "top4_seed",
    "win_title",
]
