"""The scoreboard cache: a day is kept for good only once it is over."""

import datetime as dt
import json
import time

from cbbroot.data import cache, espn


def test_a_day_fetched_before_it_was_played_is_asked_again(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path)
    day = dt.date(2026, 11, 10)
    calls = []

    def fake_get(url, headers=None):
        calls.append(url)
        return {"events": []}

    monkeypatch.setattr(espn, "_get", fake_get)
    # Cached on the 5th, when the 10th was still ahead.
    path = cache._path("cbb_scoreboard", {"day": day.isoformat()})
    path.parent.mkdir(parents=True)
    early = dt.datetime(2026, 11, 5, 18, tzinfo=dt.timezone.utc).timestamp()
    path.write_text(json.dumps({"fetched_at": early, "key": {}, "data": [{"id": "x"}]}))
    assert espn.games_on(day, today=dt.date(2026, 11, 27)) == []
    assert len(calls) == 1
    # Fetched after it was over, it is kept.
    assert espn.games_on(day, today=dt.date(2026, 11, 27)) == []
    assert len(calls) == 1


def test_a_settled_day_is_not_asked_again(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(espn, "_get", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    day = dt.date(2026, 11, 10)
    path = cache._path("cbb_scoreboard", {"day": day.isoformat()})
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"fetched_at": time.time() - 5 * 86400, "key": {},
                                "data": [{"id": "y"}]}))
    assert espn.games_on(day, today=dt.date.today()) == [{"id": "y"}]
