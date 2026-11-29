"""The site a build writes, and that a render from its data writes it again."""

import datetime as dt
import json
import re

import pytest

from cbbroot.data.loader import selection_sunday
from cbbroot.data.season import season_start
from cbbroot.web import export as EX
from cbbroot.web import history, pages
from cbbroot.web.payload import clean, round4, slug
from cbbroot.web.projection import project
from cbbroot.web.race import conference_race


@pytest.fixture(scope="module")
def site(season, tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    mp = pytest.MonkeyPatch()
    # The made-up season's own today, a history from yesterday, and no network.
    today = season.today
    mp.setattr(history, "eastern_today", lambda now=None: today)
    mp.setattr(pages, "eastern_today", lambda now=None: today)
    mp.setattr(history, "CACHE", out.parent / "history-cache.json")
    yesterday = (today - dt.timedelta(days=1)).isoformat()
    past = {"year": season.year, "metrics": history.METRICS, "days": [yesterday],
            "teams": {slug(t.school): [[5000] * len(history.METRICS)] for t in season.d1_teams},
            "seeds": {yesterday: {slug(t.school): 8 for t in season.d1_teams[:60]}}}
    mp.setattr(history, "fetch", lambda site, year, log=print: past)
    EX.SAMPLES = 3
    EX.REPLAY_SIMS = 2000
    EX.export(out, n_sims=2000, log=lambda *a: None, state=season)
    yield out
    mp.undo()


def test_dates():
    assert str(season_start(2027)) == "2026-11-02"
    assert [str(selection_sunday(y)) for y in (2026, 2027)] == ["2026-03-15", "2027-03-14"]


def test_numbers_are_cleaned_for_json():
    assert clean(float("nan")) is None
    assert clean(1e-9) == 1e-6          # a chance too small to print is not zero
    assert round4(0.123456) == 0.1235
    assert slug("Texas A&M") == "texas-a-m"


def test_every_page_is_written(site, season):
    for t in season.d1_teams:
        assert (site / "team" / slug(t.school) / "index.html").exists()
        assert (site / "data" / "team" / f"{slug(t.school)}.json").exists()
    for c in season.conferences:
        assert (site / "conference" / slug(c.name) / "index.html").exists()
    for rel in ("", "bracketology", "bubble", "this-week", "teams", "conferences",
                "how-it-works", "season-simulator", "predictions", "privacy"):
        assert (site / rel / "index.html").exists(), rel
    urls = re.findall(r"<loc>([^<]+)</loc>", (site / "sitemap.xml").read_text())
    assert len(urls) == len(list(site.rglob("index.html")))


def test_no_page_prints_a_missing_number(site):
    for page in site.rglob("index.html"):
        text = re.sub(r"<script.*?</script>", "", page.read_text(encoding="utf-8"), flags=re.S)
        text = re.sub(r"<[^>]+>", " ", text)
        for bad in (" None", " nan", "NaN", "undefined", "—", "–"):
            assert bad not in text, (page, bad)


def test_a_render_from_the_data_writes_the_same_pages(site):
    before = (site / "team" / "t000" / "index.html").read_text(encoding="utf-8")
    EX.render_site(site, log=lambda *a: None)
    after = (site / "team" / "t000" / "index.html").read_text(encoding="utf-8")
    strip = lambda s: re.sub(r"\?v=\d+|card/[^\"]+|dateModified[^,}]+|Updated \w+ \d+", "", s)
    assert strip(before) == strip(after)


def test_the_history_carries_on_from_yesterday(site, season):
    hist = json.loads((site / "data" / "history.json").read_text())
    assert hist["days"] == [(season.today - dt.timedelta(days=1)).isoformat(),
                            season.today.isoformat()]
    team = json.loads((site / "data" / "team" / "t000.json").read_text())
    assert len(team["history"]["v"]) == 2
    movers = json.loads((site / "data" / "movers.json").read_text())
    assert movers["since"] == hist["days"][0] and movers["up"] and movers["down"]


def test_the_seed_list_moves_from_yesterday(site, season):
    hist = json.loads((site / "data" / "history.json").read_text())
    proj = json.loads((site / "data" / "projection.json").read_text())
    today = hist["seeds"][season.today.isoformat()]
    assert today == {slug(season.teams[en["idx"]].school): en["line"] for en in proj["entries"]}
    seeds = history.seed_moves(hist)
    assert seeds["since"] == (season.today - dt.timedelta(days=1)).isoformat()
    assert all(m == "new" or 8 - today[t] == m for t, m in seeds["moves"].items())
    assert 'class="sdmv' in (site / "bracketology" / "index.html").read_text(encoding="utf-8")


def test_last_night_is_valued_from_the_morning_before(site, season):
    last = json.loads((site / "data" / "lastnight.json").read_text())
    assert last["day"] == max(g["day"] for g in season.games
                              if g["status"] != 0 and g["day"] < season.today.isoformat())
    assert last["stakes"]
    team = json.loads((site / "data" / "team" / "t000.json").read_text())
    assert team["last"]["day"] == last["day"]
    assert set(team["last"]["before"]) >= {"make_field", "win_title"}
    front = (site / "index.html").read_text(encoding="utf-8")
    assert "results that mattered" in front and "Biggest moves since" in front


def test_each_team_has_a_calendar_to_subscribe_to(site):
    ics = (site / "team" / "t000" / "calendar.ics").read_bytes().decode("utf-8")
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert ics.count("BEGIN:VEVENT") == ics.count("END:VEVENT") >= 1
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))
    page = (site / "team" / "t000" / "index.html").read_text(encoding="utf-8")
    assert "webcal://" in page and "calendar.ics" in page


def test_the_football_guide_can_read_each_school(site, season):
    summary = json.loads((site / "data" / "summary.json").read_text())
    t = season.d1_teams[0]
    slug_, field, title = summary["teams"][t.espn_id]
    assert slug_ == slug(t.school) and 0 <= title <= field <= 1
    assert "/data/summary.json\n  Access-Control-Allow-Origin: *" in (site / "_headers").read_text()


def test_the_payload_is_small(site):
    biggest = max(p.stat().st_size for p in (site / "data" / "team").glob("*.json"))
    assert biggest < 200_000
    json.loads((site / "data" / "state.json").read_text())


def test_the_projection_is_a_whole_field(season):
    proj = project(season)
    p = season.params
    teams = [e["idx"] for e in proj["entries"]]
    assert len(teams) == len(set(teams)) == p.field_size
    autos = [e for e in proj["entries"] if e["bid"] == "auto"]
    assert len(autos) == len(season.conferences)


def test_magic_numbers_and_clinches_agree_with_the_standings(season):
    for c in season.conferences:
        race = conference_race(season, c)
        assert sum(1 for m in race if m["status"] == "clinched") <= len(c.team_idxs)
        for m in race:
            if m["status"] == "alive":
                assert m["magic"] >= 1 and m["chaser"] is not None


def test_pages_end_on_questions_people_search(site):
    conf = sorted((site / "conference").iterdir())[0].name
    for rel in ("", "bracketology", "bubble", "predictions", "team/t000", f"conference/{conf}"):
        text = (site / rel / "index.html").read_text(encoding="utf-8")
        assert '<section class="faq">' in text, rel
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)
        kinds = [json.loads(b).get("@type") for b in blocks]
        assert "FAQPage" in kinds, rel


def test_eastern_time_follows_daylight_saving():
    utc = dt.timezone.utc
    assert pages.to_eastern(dt.datetime(2027, 3, 14, 6, 59, tzinfo=utc)).hour == 1
    assert pages.to_eastern(dt.datetime(2027, 3, 14, 7, 0, tzinfo=utc)).hour == 3
    assert pages.to_eastern(dt.datetime(2026, 11, 1, 5, 59, tzinfo=utc)).hour == 1
    assert pages.to_eastern(dt.datetime(2026, 11, 1, 6, 0, tzinfo=utc)).hour == 1
    assert pages.to_eastern(dt.datetime(2026, 11, 1, 6, 0, tzinfo=utc)).minute == 0
    assert pages.to_eastern(dt.datetime(2026, 12, 1, 0, 30, tzinfo=utc)).day == 30
