"""Write the whole site out as static files.

The simulation does not depend on which team is picked, so every team's
guide is built ahead of time and any static host can serve the result.

    site/
      index.html                   the front page
      team/<slug>/index.html       a team's page, which the app then takes over
      conference/<slug>/index.html each conference's race
      bracketology/, bubble/, this-week/, teams/, conferences/, how-it-works/
      data/state.json              the season and every game
      data/league.json             every team's odds
      data/team/<slug>.json        one team's guide
      static/                      the stylesheet, the script, the font, icons
      sitemap.xml, robots.txt, llms.txt, 404.html, _headers
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import time
from pathlib import Path

import numpy as np

from ..config import METRIC_NAMES, SimConfig
from ..data.loader import load_season
from ..sim.engine import run_league
from ..sim.leverage import headline, swings
from ..sim.sample import sample_season
from . import calendar, cards, history, pages, questions
from .payload import clean, league_payload, round4, slug, state_payload, team_payload
from .projection import project, project_fixed
from .race import conference_race
from .site_state import SiteState

HERE = Path(__file__).resolve().parent
DEFAULT_SIMS = int(os.environ.get("CBBROOT_SIMS") or 200_000)
# Seasons written out whole for the Sim a season page.
SAMPLES = int(os.environ.get("CBBROOT_SAMPLES") or 100)
# Seasons for valuing the last day's results, from the morning before them.
REPLAY_SIMS = int(os.environ.get("CBBROOT_REPLAY_SIMS") or 50_000)
BUILD = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")


def _write(path: Path, obj) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(obj, separators=(",", ":"), allow_nan=False)
    path.write_text(data, encoding="utf-8")
    return len(data)


def render(template: str, head: str, main: str, kind: str, boot: dict, extra: str = "") -> str:
    return (template.replace("<!--HEAD-->", head).replace("<!--MAIN-->", main)
            .replace("<!--EXTRA-->", extra)
            .replace("<!--KIND-->", kind)
            .replace("<!--BOOT-->", json.dumps(boot, separators=(",", ":")))
            .replace('/static/app.css"', f'/static/app.css?v={BUILD}"')
            .replace('/static/app.js"', f'/static/app.js?v={BUILD}"')
            # Everything under /static/ is cached for a year, so the icons
            # carry the build too, or a new mark would not show.
            .replace('/static/icon.svg"', f'/static/icon.svg?v={BUILD}"')
            .replace('/static/favicon.ico"', f'/static/favicon.ico?v={BUILD}"')
            .replace('/static/apple-touch-icon.png"', f'/static/apple-touch-icon.png?v={BUILD}"')
            .replace('/static/site.webmanifest"', f'/static/site.webmanifest?v={BUILD}"'))


def write_page(out: Path, rel: str, html_text: str) -> None:
    path = out / rel / "index.html" if rel else out / "index.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html_text, encoding="utf-8")


def stakes(lg, metric: str = "make_field") -> list[dict]:
    """The window's games ranked by the places in the field each moves: half
    the summed swing in every team's chance of making it, times 2p(1-p), so
    a lopsided game counts for less than a toss-up. Once the bracket is out
    nothing moves the field, and the measure is the title."""
    mi = lg.metric_names.index(metric)
    n = lg.n_sims
    out = []
    for gi, g in enumerate(lg.window_games):
        n1 = float(lg.n_home_wins[gi])
        n2 = n - n1
        if n1 < 1 or n2 < 1:
            continue
        k1 = lg.cond_counts[gi, mi, :].astype(np.float64)
        k2 = lg.team_counts[:, mi] - k1
        d = k1 / n1 - k2 / n2
        p = n1 / n
        places = 0.5 * np.abs(d).sum() * 2 * p * (1 - p)
        col = {int(t): j for j, t in enumerate(lg.d1_idx)}
        own = [col[t] for t in (g["away_idx"], g["home_idx"]) if t in col]
        rest = [int(j) for j in np.argsort(-np.abs(d)) if int(j) not in own][:3]
        movers = ([(int(lg.d1_idx[j]), 100 * float(d[j])) for j in own]
                  + [(int(lg.d1_idx[j]), 100 * float(d[j])) for j in rest if abs(d[j]) >= 0.002])
        out.append({"game": g, "places": float(places), "movers": movers,
                    "p_home": p})
    out.sort(key=lambda s: -s["places"])
    return out


def finals_rows(lg, conf) -> list[dict]:
    f = lg.finals.get(conf.name)
    if not f:
        return []
    teams, won = f["teams"], f["won"]
    rows = []
    for i in range(len(teams)):
        for j in range(i + 1, len(teams)):
            n = int(won[i, j] + won[j, i])
            if not n:
                continue
            wa = won[i, j] / n
            a, b = teams[i], teams[j]
            if wa < 0.5:
                a, b, wa = b, a, 1 - wa
            rows.append({"a": a, "b": b, "p": n / lg.n_sims, "a_wins": float(wa)})
    rows.sort(key=lambda r: -r["p"])
    return rows[:6]


def page_urls(out: Path) -> list[str]:
    """Every page on disk, shallowest first."""
    found = [p.parent.relative_to(out) for p in out.rglob("index.html")]
    found = [r for r in found if r.parts[:1] not in (("data",), ("static",))]
    found.sort(key=lambda r: (len(r.parts), r.as_posix()))
    return [pages.SITE_URL + "/" + "".join(f"{part}/" for part in r.parts) for r in found]


def write_meta(out: Path, state, teams, league) -> None:
    (out / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {pages.SITE_URL}/sitemap.xml\n", encoding="utf-8")
    (out / "_headers").write_text(
        "/data/*\n  Cache-Control: public, max-age=600\n"
        "/data/summary.json\n  Access-Control-Allow-Origin: *\n"
        "/team/*/calendar.ics\n  Content-Type: text/calendar; charset=utf-8\n"
        "  Cache-Control: public, max-age=3600\n"
        "/static/*\n  Cache-Control: public, max-age=31536000, immutable\n", encoding="utf-8")
    lines = [f"# {pages.SITE_NAME}", "",
             "> A Monte Carlo rooting guide for college basketball: every Division I team's "
             "odds of making the 76-team NCAA tournament, its seed, and which games to root "
             "for this week.", "",
             f"- [Bracketology]({pages.SITE_URL}/bracketology/): the field if the season ended today",
             f"- [Bubble watch]({pages.SITE_URL}/bubble/): the teams near the cut line",
             f"- [This week]({pages.SITE_URL}/this-week/): the week's games ranked by their effect",
             f"- [Predictions]({pages.SITE_URL}/predictions/): every contender's chance to reach "
             "each round of the NCAA tournament",
             f"- [Season simulator]({pages.SITE_URL}/season-simulator/): one simulated season "
             "played to the title",
             f"- [How it works]({pages.SITE_URL}/how-it-works/): the model", "",
             "Each team's page also has a calendar to subscribe to at "
             f"{pages.SITE_URL}/team/<team>/calendar.ics: its games and the games to root for.",
             "", "## Teams", ""]
    for t in sorted(teams, key=lambda t: t.school):
        lines.append(f"- [{t.school}]({pages.SITE_URL}/team/{slug(t.school)}/): {t.conference}")
    (out / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_summary(out: Path, payload: dict, lg_rows: dict) -> None:
    """Each team's address and its two headline chances, by ESPN's team id,
    which a school keeps across sports. The football guide reads it to point
    each of its teams at the same school's basketball page."""
    cols = lg_rows["metrics"]
    field, title = cols.index("make_field"), cols.index("win_title")
    odds = {r[0]: r[1:] for r in lg_rows["rows"]}
    teams = {}
    for t in payload["teams"]:
        p = odds.get(t["idx"])
        if t.get("espn") and p:
            teams[str(t["espn"])] = [t["slug"], round(p[field], 4), round(p[title], 4)]
    _write(out / "data" / "summary.json",
           {"site": pages.SITE_URL, "build": payload.get("build"), "teams": teams})


def sitemap(urls) -> str:
    day = dt.datetime.now(dt.timezone.utc).date().isoformat()
    items = "".join(f"  <url><loc>{u}</loc><lastmod>{day}</lastmod></url>\n" for u in urls
                    if not u.endswith(("/how-it-works/", "/privacy/")))
    items += f"  <url><loc>{pages.SITE_URL}/how-it-works/</loc></url>\n"
    items += f"  <url><loc>{pages.SITE_URL}/privacy/</loc></url>\n"
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + items + "</urlset>\n")


def export(out: Path, n_sims: int = DEFAULT_SIMS, log=print, state=None) -> None:
    """Simulate, write the data, then write every page from the data."""
    t0 = time.perf_counter()
    state = state or load_season()
    week = state.default_week()
    window = (week, week + 1)
    ki = state.kernel_inputs(())
    fixed = bool(ki.fx_on)
    log(f"{state.year} season, week {week}: {len(state.remaining_games)} games left"
        + (", bracket set" if fixed else ""))
    lg = run_league(state, SimConfig(n_sims=n_sims), window_weeks=window,
                    progress=lambda d, n: log(f"  simulated {d:,} / {n:,}") if d % 50_000 == 0 or d == n else None)
    log(f"  simulation done in {lg.elapsed:.0f}s")

    # Every simulated season fills the same places: 76, or the real field.
    field = int((ki.fx_line > 0).sum()) if fixed else state.params.field_size
    made = lg.team_counts[:, METRIC_NAMES.index("make_field")].sum() / lg.n_sims
    if abs(made - field) > 0.01:
        raise SystemExit(f"field chances add to {made:.2f}, not {field}")

    # Last night, valued from the morning before it.
    last = last_night(state, log)

    # The season so far, a day at a time.
    today = history.eastern_today()
    league_rows = [{"team": lg.names[j],
                    "p": dict(zip(lg.metric_names, (lg.team_counts[j] / lg.n_sims).tolist()))}
                   for j in range(len(lg.d1_idx))]
    hist = history.record(history.fetch(pages.SITE_URL, state.year, log), today, league_rows)
    proj = project_fixed(state, ki) if fixed else project(state)
    if not fixed:
        history.record_seeds(hist, today, {slug(state.teams[en["idx"]].school): en["line"]
                                           for en in proj["entries"]})
    history.save(hist)

    if out.exists():
        shutil.rmtree(out)
    (out / "data").mkdir(parents=True)
    bracket = None
    if fixed:
        bracket = {"regions": list(ki.regions),
                   "slots": [[int(a), int(b)] for a, b in ki.fx_slot],
                   "line": {int(t): int(ki.fx_line[t]) for t in np.flatnonzero(ki.fx_line)},
                   "bid": {int(t): int(ki.fx_bid[t]) for t in np.flatnonzero(ki.fx_line)}}
    size = _write(out / "data" / "state.json",
                  state_payload(state, lg, build=BUILD, window=window, bracket=bracket))
    size += _write(out / "data" / "league.json", league_payload(lg))
    size += _write(out / "data" / "projection.json", clean(proj))
    measure = "win_title" if fixed else "make_field"
    size += _write(out / "data" / "stakes.json", clean(
        [{"id": x["game"]["game_id"], "places": x["places"], "movers": x["movers"],
          "p": x["p_home"]} for x in stakes(lg, measure)]))
    size += _write(out / "data" / "finals.json", clean(
        {c.name: finals_rows(lg, c) for c in state.conferences}))
    size += _write(out / "data" / "history.json", hist)
    size += _write(out / "data" / "movers.json", clean(
        history.movers(hist, "win_title" if fixed else "make_field")))
    lday, lprev = last if last else (None, None)
    size += _write(out / "data" / "lastnight.json", clean(
        {"day": lday, "measure": measure,
         "stakes": [{"id": x["game"]["game_id"], "places": x["places"], "movers": x["movers"],
                     "p": x["p_home"]} for x in stakes(lprev, measure)] if lprev else []}))
    for t in state.d1_teams:
        tp = team_payload(state, lg, t.idx, build=BUILD)
        tp["history"] = history.team_series(hist, t.school)
        if lprev:
            tp["last"] = last_for_team(lprev, t.idx, lday)
        size += _write(out / "data" / "team" / f"{slug(t.school)}.json", tp)
    for i in range(SAMPLES):
        size += _write(out / "data" / "season" / f"{i}.json", sample_season(state, 1000 + i, ki))
    log(f"  {size / 1e6:.1f} MB of data")
    render_site(out, log=log)
    log(f"{out}: built in {time.perf_counter() - t0:.0f}s")


def last_night(state, log=print):
    """The last finished day, played again from the morning before it, so
    each of its games has the two numbers an upcoming game has. None
    before the season's first results."""
    today = history.eastern_today().isoformat()
    days = [g["day"] for g in state.games if g["status"] != 0 and g["day"] < today]
    if not days:
        return None
    day = max(days)
    before = state.as_of(dt.date.fromisoformat(day))
    lg = run_league(before, SimConfig(n_sims=REPLAY_SIMS), window_days=(day,))
    log(f"  {day} played again in {lg.elapsed:.0f}s: {len(lg.window_games)} games")
    return day, lg


def last_for_team(lg, team_idx: int, day: str) -> dict:
    """One team's view of the last day: its chances that morning, and each
    of that day's games that moved one of them beyond the simulation's
    noise, with its own game always in."""
    j = lg.slot(team_idx)
    sw = swings(lg, j)
    before = headline(lg, j)
    games = []
    for gi, g in enumerate(lg.window_games):
        own = team_idx in (g["home_idx"], g["away_idx"])
        if not own and not sw["sig"][gi].any():
            continue
        games.append({"id": g["game_id"],
                      "h": [round4(x) for x in sw["p_if_home"][gi]],
                      "a": [round4(x) for x in sw["p_if_away"][gi]],
                      "s": "".join("1" if x else "0" for x in sw["sig"][gi])})
    return clean({"day": day, "metrics": sw["metrics"],
                  "before": {m: before[m]["p"] for m in before}, "games": games})


def read(out: Path, name: str, default=None):
    path = out / "data" / name
    if default is not None and not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def render_site(out: Path, log=print, with_cards: bool = True) -> None:
    """Every page, from the data files already in ``out/data``. A full build
    and a republish both end here."""
    payload = read(out, "state.json")
    state = SiteState.from_payload(payload)
    build = payload.get("build") or BUILD
    lg_rows = read(out, "league.json")
    n = int(lg_rows["n_sims"])
    names = {t.idx: t for t in state.teams}
    league = [{"idx": r[0], "team": names[r[0]].school, "conference": names[r[0]].conference,
               "p": dict(zip(lg_rows["metrics"], r[1:]))} for r in lg_rows["rows"]]
    proj = read(out, "projection.json")
    games = {g["game_id"]: g for g in state.games}
    st = [{"game": games[x["id"]], "places": x["places"], "movers": x["movers"],
           "p_home": x.get("p")} for x in read(out, "stakes.json") if x["id"] in games]
    finals = read(out, "finals.json")
    lastnight = read(out, "lastnight.json", {"day": None, "stakes": []})
    lastnight["stakes"] = [{"game": games[x["id"]], "places": x["places"], "movers": x["movers"],
                            "p_home": x.get("p")}
                           for x in lastnight.get("stakes", []) if x["id"] in games]
    movers = read(out, "movers.json", {"since": None, "up": [], "down": []})
    seed_moves = history.seed_moves(read(out, "history.json", {}))

    if (out / "static").exists():
        shutil.rmtree(out / "static")
    shutil.copytree(HERE / "static", out / "static")
    manifest = out / "static" / "site.webmanifest"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace('.png"', f'.png?v={build}"'),
                        encoding="utf-8")
    template = (HERE / "templates" / "page.html").read_text(encoding="utf-8")
    boot = {"build": build}
    teams = sorted(state.d1_teams, key=lambda t: t.school)
    for i, t in enumerate(teams, 1):
        tp = json.loads((out / "data" / "team" / f"{slug(t.school)}.json").read_text(encoding="utf-8"))
        card = None
        if with_cards:
            cards.team_card(t, tp, state.year, out / "card" / f"{slug(t.school)}.png")
            card = f"{pages.SITE_URL}/card/{slug(t.school)}.png?v={build}"
        (out / "team" / slug(t.school)).mkdir(parents=True, exist_ok=True)
        (out / "team" / slug(t.school) / "calendar.ics").write_text(
            calendar.team_calendar(state, t, tp), encoding="utf-8", newline="")
        write_page(out, f"team/{slug(t.school)}", render(
            template, pages.team_head(state, t, tp, card, proj),
            pages.team_body(state, t, tp) + pages.team_writeup(state, t, tp, proj),
            "teampage", {**boot, "team": slug(t.school), "depth": 2}))
        if i % 60 == 0 or i == len(teams):
            log(f"  wrote {i} / {len(teams)} team pages")

    for c in state.conferences:
        rows = sorted((r for r in league if r["conference"] == c.name),
                      key=lambda r: (-r["p"]["win_conf_tourney"], r["team"]))
        race = pages.race_html(state, c, conference_race(state, c))
        faq = questions.conference(state, c, rows)
        write_page(out, f"conference/{slug(c.name)}", render(
            template, pages.conference_head(state, c, rows, n, faq),
            pages.conference_body(state, c, rows, n, finals.get(c.name) or [], race)
            + (pages.faq_html(faq) if faq else ""),
            "info", {**boot, "depth": 2}))

    top = sorted(league, key=lambda r: -r["p"]["win_title"])[:5]
    cards.site_card([(r["team"], r["p"]["win_title"]) for r in top], state.year,
                    out / "card" / "site.png")
    site_card = f"{pages.SITE_URL}/card/site.png?v={build}"

    def info(rel, title, desc, body, extra="", faq=None):
        url = f"{pages.SITE_URL}/{rel}/" if rel else pages.SITE_URL + "/"
        depth = len(rel.split("/")) if rel else 0
        ld = [pages.page_ld(title, desc, url)] + ([] if rel else [pages.website_ld()])
        if faq:
            ld.append(pages.faq_ld(faq))
            body += pages.faq_html(faq)
        write_page(out, rel, render(template, pages.head(title, desc, url, card=site_card,
                                                         ld=ld),
                                    body, "info" if rel else "home", {**boot, "depth": depth},
                                    extra))

    top = max(league, key=lambda r: r["p"]["win_title"])
    info("", f"College basketball rooting guide {state.year}: NCAA tournament odds for every team",
         f"Every Division I team's chance of making the 76-team NCAA tournament, its likeliest "
         f"seed and the games to root for this week. {top['team']} wins the title in "
         f"{pages.pct(top['p']['win_title'])} of {pages.sims(n)} simulated seasons.",
         pages.home_body(state, league, proj, st, n, lastnight, movers),
         faq=questions.home(state, league, proj, n))
    info("bracketology", f"Bracketology {state.year}: the projected 76-team NCAA tournament field",
         "The NCAA tournament field if the season ended today, seeded by a committee model that "
         "picked 105 of 108 at-large teams correctly from 2024 to 2026.",
         pages.bracketology_body(state, proj, league, n, seed_moves),
         faq=questions.bracketology(state, proj, league, n))
    info("predictions", f"NCAA tournament predictions {state.year}: every team's odds to "
         "reach each round",
         "Every contender's chance to make the NCAA tournament, the Sweet 16, the Elite Eight, "
         "the Final Four, the title game and to win it all, from simulated seasons.",
         pages.predictions_body(state, proj, league, n),
         faq=questions.predictions(state, league, n))
    info("bubble", f"Bubble watch {state.year}: NCAA tournament odds near the cut line",
         "The last teams in and the first out of the projected field, with each team's chance "
         "of making the NCAA tournament.", pages.bubble_body(state, proj, league, n),
         faq=questions.bubble(state, proj, league))
    info("this-week", "This week in college basketball: the games that move the NCAA field",
         "The week's games ranked by how many places in the NCAA tournament field each result moves.",
         pages.this_week_body(state, st, n), faq=questions.this_week(state, st))
    info("teams", "Every Division I team's NCAA tournament odds",
         "All 365 teams, by conference, with each one's chance of making the NCAA tournament.",
         pages.teams_body(state, league))
    info("conferences", "Every conference's race and automatic bid",
         "The 32 Division I conferences and the favourite to take each one's automatic bid.",
         pages.conferences_body(state, league))
    info("how-it-works", f"How the {pages.SITE_NAME} works: the model behind the odds",
         "How the season is simulated, how the committee is modelled, and how a game's worth "
         "to your team is measured.", pages.method_body(state, n))
    samples = len(list((out / "data" / "season").glob("*.json")))
    info("season-simulator", f"College basketball season simulator {state.year}: the rest "
         "of the season to the national title",
         "Play out the rest of the college basketball season: every game, every conference "
         "tournament, Selection Sunday and the NCAA tournament bracket, one simulated season "
         "at a time.", pages.sim_body(state),
         extra=(f'<script>const CBB_SAMPLES = {samples};</script>'
                f'<script src="/static/season.js?v={build}" defer></script>'))
    info("privacy", f"Privacy | {pages.SITE_NAME}",
         f"What {pages.SITE_NAME} keeps in your browser, how visits are counted and who else "
         "sees a request. It has no accounts.", pages.privacy_body())
    (out / "404.html").write_text(render(
        template, pages.head("No page here", "", pages.SITE_URL + "/404", index=False),
        pages.not_found_body(), "info", {**boot, "depth": 0}), encoding="utf-8")

    write_meta(out, state, teams, league)
    write_summary(out, payload, lg_rows)
    (out / "sitemap.xml").write_text(sitemap(page_urls(out)), encoding="utf-8")
