import pytest

from cbbroot.config import SimConfig
from cbbroot.data.synthetic import synthetic_season
from cbbroot.sim.engine import run_league


@pytest.fixture(scope="session")
def season():
    """A made-up season, its first forty days played."""
    return synthetic_season()


@pytest.fixture(scope="session")
def league(season):
    """A few thousand simulated seasons of it."""
    w = season.default_week()
    return run_league(season, SimConfig(n_sims=3000, batch_size=3000), window_weeks=(w, w + 1))
