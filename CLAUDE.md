# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Monte Carlo men's college basketball simulator, the sibling of cfbroot. It
plays the rest of the season 200,000 times, conference tournaments and NCAA
tournament included, and tells a fan which games to root for, published as a
static site at https://cbb.cfbroot.com, named CBB Rooting Guide (the code and
repository keep the name cbbroot). There is no server at runtime: a GitHub
Actions build simulates the season, writes HTML and JSON, and uploads it to
Cloudflare Pages.

## Commands

```bash
pip install -e .                        # the package, editable
pytest -q                               # the whole suite, about twenty seconds
pytest tests/test_formats.py -q         # one file
cbbroot serve --sims 20000              # a small build, served on 127.0.0.1:8000
cbbroot export --out site --sims 200000 # the whole static site
cbbroot render --out site               # the pages again from a local build's data
cbbroot republish --out site            # the pages again, numbers as published
cbbroot guide --team Duke               # one team's odds in the terminal
cbbroot refresh                         # re-pull the season into the cache
```

Calibration modules print the numbers hard-coded in `config.py`, and are how
those numbers are justified. They are slow and hit ESPN:

```bash
python -m cbbroot.calibration   # home court, sigma, BPI against the market
python -m cbbroot.backtest      # the committee model against 2024-26's fields
python tools/formats.py         # conference tournament formats from 2026's results
```

Environment: `CBBROOT_SIMS`, `CBBROOT_REPLAY_SIMS`, `CBBROOT_SAMPLES`,
`CBBROOT_SITE_URL`, `CBBROOT_CACHE`, `CBBROOT_GA_ID` and
`CBBROOT_HISTORY_STRICT` steer a build. ESPN needs no key.

## Architecture

Data in, simulations in the middle, a static site out.

**`data/`** turns ESPN's scoreboard, standings and power index into a
`SeasonState`. `loader.py` is the entry point. `espn.py` fetches one Eastern
day of the scoreboard per request (ranges return 400) on eight threads.
`season.py` classifies every game as regular season, conference tournament,
NCAA or other, and holds `kernel_inputs()`, which flattens everything into
numpy arrays once so the kernel never touches Python objects.
`conference_rules.py` has each conference's tournament format and the site's
short names. `cache.py` keeps responses on disk and falls back to a stale copy
rather than failing a build. `synthetic.py` makes the small made-up season the
tests run on.

**`sim/`** is the engine. `kernels.py` is numba, compiled once and cached, and
runs every simulated season in parallel: play the games, order the
conferences, play their tournaments, fit the margin rating and wins above
bubble, pick and seed the field, play the opening round and the bracket.
`engine.py` wraps it and returns `LeagueResults`, one simulation that serves
every team. `leverage.py` turns it into a team's guide, with Wilson intervals,
Newcombe differences and a false discovery rate correction within each week.
`sample.py` replays a single season in full for Sim a season, through the
kernel's own functions.

**`web/`** writes the site. `export.py` simulates, writes the data files, then
calls `render_site()`, which reads only those files and writes every page.
`pages.py` builds each page's head and body as strings, including the written
section that stays on screen after the app loads and is what crawlers read.
`projection.py` is the field if the season ended today. `race.py` is each
conference's magic numbers. `cards.py` draws the share images with Pillow.
`static/app.js` and `static/season.js` are vanilla JavaScript, no build step.

### Things worth knowing before changing them

- **One simulation serves every team.** Conditioning on a game's result is a
  slice of counts already collected, not a second run, which is why
  `cond_counts` is shaped `(games, metrics, teams)`. Only the next two weeks'
  games get the full table; every remaining game gets the split for its own
  two teams (`rem_home_cond`, `rem_away_cond`).
- **The kernel is compiled and cached by source hash.** Editing anything under
  `sim/` invalidates it and costs about a minute on the next run.
- **Every published number passes a guard.** `export.py` refuses to publish if
  the field chances do not add up to 76.
- **A tournament format must pair off evenly.** Each round's field is the new
  entrants plus the survivors, sorted by seed and paired best with worst,
  which reproduces fixed brackets and step ladders alike. `valid()` checks a
  format halves cleanly to one team, and `tests/test_formats.py` runs it over
  every conference at every size.
- **Ineligible teams.** `config.INELIGIBLE` lists teams still moving up to
  Division I. They play their conference tournament; if one wins, the
  runner-up takes the bid. Le Moyne is eligible from 2027.
- **Days are Eastern.** A game's day is its tip time at UTC minus five, so a
  late West Coast game sits with the day it started in the East.
- **ESPN quirks.** November's multi-team events also carry the `TRNMNT` type,
  so conference tournament games are only those from February 20 on. ESPN
  also flags two conference members meeting at one of those events (Kansas
  and Houston at the Players Era) as a conference game; `build_season`
  drops the flag for any `TRNMNT` game, or the standings count it.
  Selection Sunday is the Sunday from March 11 to 17. NCAA games are matched
  on their note, `Men.s Basketball Championship`, since ESPN uses both
  apostrophes; the note also names the region and round. Dark logos are the
  same path with `500-dark`.
- **A day is cached for good only once it is over.** `espn.games_on` keeps a
  finished day for 30 days, but only a copy fetched after that day ended. A
  copy fetched while the day was still ahead holds its games unplayed, and
  once that was kept for a month (the site showed three weeks of results as
  still to play).
- **Tournament games are in the guide once both teams are known.** A
  scheduled conference tournament or NCAA game is a row like any other, its
  result drawn with the season, and the kernel's bracket takes that result
  when the two teams meet (`_pinned`). That is what lets a bubble team see
  which upsets to root against in Championship Week. A tournament game
  already played is decided by `dead` and logged with margin -1, so it is
  not counted twice in the committee's sheets. Records (`wins`, `h_rec`)
  count the regular season only.
- **From Selection Sunday the bracket is the real one.** `SeasonState.ncaa_bracket`
  reads ESPN's first-round and opening-round games (region and seed from the
  note and `curatedRank`) and the kernel's `_fixed_bracket` plays it, keeping
  every result. Which regions meet in the semifinals comes from ESPN once
  those games exist, else `config.FINAL_FOUR`, else the best 1 seed's region
  against the worst's. Set `FINAL_FOUR` on Selection Sunday. After that the
  front page and stakes count games in title odds, Bracketology shows the
  bracket and Bubble says the field is set. `SeasonState.as_of(day)` replays
  any past day: the 2026 tournament as of a given morning is the test
  (`as_of(day, known_until=day + 1 day)` on `load_season(2026)`).
- **The last day is played again.** `export.last_night` takes the season as it
  stood the morning of the last day with results (`as_of`) and simulates it
  with that day's games as the window (`CBBROOT_REPLAY_SIMS`, 50,000), so a
  finished game has the two numbers an upcoming one has. A team's JSON
  carries `last`; `data/lastnight.json` ranks the day's games for the front
  page.
- **History lives in the site.** `web/history.py` reads the published
  `data/history.json`, sets today's (Eastern) numbers and writes it back,
  with a copy in the cache. A team's JSON carries its own series and
  `data/movers.json` the day's biggest moves. The publish workflow sets
  `CBBROOT_HISTORY_STRICT`, so a build that can read neither the site nor the
  cache stops instead of publishing a history that lost its past; a domain
  that does not resolve counts as no site yet.
- **Each team has a calendar.** `web/calendar.py` writes
  `team/<slug>/calendar.ics` from the team's JSON: its own games and, each
  day, the two other games worth most to it, with the side to root for. Calendar
  apps fetch it again on their own (six hours asked).
- **A template or stylesheet change does not need a simulation.**
  `render_site()` writes every page from `data/` alone, so `cbbroot render`
  redoes a local build and `republish.py` fetches the live site's data and
  does the same. `site_state.py` rebuilds what `pages.py` reads from
  `state.json`. Anything new `pages.py` reads off a season has to be in
  `state.json` and `SiteState`, or a republished page loses it.
- **The sitemap is read off the disk.** `export.page_urls()` lists every
  `index.html` that `render_site()` wrote, so a new kind of page needs no
  sitemap edit.
- **Payload size is deliberate.** A team's JSON keeps only the games that clear
  significance on some measure, plus its own games, rounded to four places.
  Everything added to a payload goes through `clean()`, which turns NaN into
  null and keeps a chance too small to print at 1e-6 rather than zero.
- **Live scores never touch the build.** The browser reads ESPN's scoreboard
  itself, every twenty seconds while a game is on and every three minutes
  otherwise.
- **Analytics is off until a build has an id.** `CBBROOT_GA_ID` (the
  repository variable `GA_ID`) writes Google Analytics into every head,
  cookieless where consent would be needed. Since 2026-11-29 it is cfbroot's
  own id, so both guides count in one property and a reader who crosses from
  one to the other stays one user; reports tell them apart by hostname.
  Opening a page with `?me` stops
  that browser being counted; `?me=off` undoes it. `app.js` sends
  `pick_team` and `switch_measure`, `season.js` sends `new_season`.
- **Hover works as on the football guide.** Any link to `/team/<slug>/`, on any
  page, opens a card (`setupHover` in app.js): record, AP rank, odds, the last
  five results and the next three games with win chances, from `state.json` and
  `league.json`, fetched on the first hover. Anything else with a `title` shows
  it at once in `#ctip`; the title moves to `data-tt` so the browser's own tip
  does not show as well. A fan chip's `data-note` is a line on its card. On a
  touch screen a tap on a chart shows its tip and a team link stays a link.
- **Every page ends on questions,** worded as searches and answered from the
  build's numbers: a team's in `pages.team_questions` (where it sits in the
  projection, when it plays next, who to root for this week, its record), every
  other page's in `web/questions.py`, each with FAQ structured data.
- **The bracketology page keeps seed moves.** Each build records the projected
  seed line of every team in the field in `history.json` under `seeds` (ten
  days kept), and Bracketology and the cut line mark each team's move since the
  last day before today's.
- **Thirteen measures.** The bracket path is every round: the field, the
  round of 32, the Sweet 16, the Elite Eight, the Final Four, the title game
  and the title. Seeding and the conference race are chips under it. Every
  measure has its swings kept (`SWING_METRICS` is `METRIC_NAMES`), since
  each is a button that switches the guide.

## Conventions

- **Commits**: author Kai Goodsell <goodsellkai@gmail.com>, and no Claude
  co-author trailer. Push with
  `git -c credential.helper= -c 'credential.helper=!"/c/Program Files/GitHub CLI/gh.exe" auth git-credential' push`.
- **Writing**: plain and short, in READMEs, comments, commit messages and UI
  text. No em dashes, no "comprehensive", no "seamlessly", no stock AI phrasing.
  Comments explain why, not what. Site text is direct and a little formal,
  without hedges, and does not describe what the reader can already see.
  Nothing on the site suggests the numbers are less than accurate.
- **Percentages** show to hundredths. A chance that rounds to nothing shows
  as `<0.01%`.
- **Tests and checks** run with a few thousand seasons, not millions. Do not
  benchmark unless asked.
- **Dev servers** go through `preview_start` and `.claude/launch.json`, never a
  backgrounded Bash process.
- **Model parameters** live in `config.py` and are measured. Each names the
  module that produces it. `rating_sd_start` is the exception, set from a
  lower bound until a full season of daily BPI is on hand.
- **The look**: Mist (`#e9eef2`) and Steel (`#4e6a82`) are the two mild
  colours, and Rim orange (`#dd6519`) is the only accent, used for the side to
  root for and the measure chosen. One self-hosted typeface, Archivo. The mark is a rim-orange
  basketball tilted on a deep steel tile (`static/icon.svg`; `tools/icons.py` draws
  the PNGs and the favicon from the same shapes). Keep it unless Kai asks for a
  redesign.
- **Charts, not sentences** (Kai, 2026-11-27: too much text, people have no
  attention span). A team's page opens on a band in its own colour
  (`pages.band_tone` picks white or dark text; the colour comes from the
  scoreboard, since the power index has none) with a half court drawn faintly
  across it (`--court`), its season as opponents' logos marked W or L, its next
  game (`renderNext`), and its road through the bracket as a staircase. On the
  band the chosen measure is a white tile underlined in rim, which reads on
  any team's colour. The games to root for are a tornado about the team's
  chance now: right, in rim, the gain if the side to root for wins; left, in
  steel, the loss if not. The front page draws each game as a butterfly (each
  side's gain from winning, the teams riding on it beneath as chips), last
  night as results and chips of who moved, the biggest moves as bars, and the
  bubble as a ladder either side of the cut line. A page's intro is one line.
  Class names are global: `.bl` (a bracket line) once squashed the tornado's
  left bars, and `.next` (the strip's upcoming games) once swelled into the
  next-game box, so give anything new a name nothing else uses.
