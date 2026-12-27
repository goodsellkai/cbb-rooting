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

### In a cloud session

A cloud session starts from a fresh Linux checkout: no virtualenv, no cached
simulator, no `.env`, and the hooks in `.claude/settings.json` do not run.

```bash
pip install -e . pytest
```

The first test run compiles the simulator, which takes a minute or two. On Kai's
Windows laptop the interpreter is `.venv/Scripts/python.exe` instead of `python`.

Builds read `site.api.espn.com` and `site.web.api.espn.com`, logos come from
`a.espncdn.com`, and a republish reads `cbb.cfbroot.com`. If one is blocked, say
which and stop rather than working around it.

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

### Rules that hold everywhere

- Anything added to a payload goes through `clean()`, and `export.py` refuses to
  publish if the field chances do not add up to 76.
- Editing anything under `sim/` recompiles the kernel, about a minute.
- A template, stylesheet or script change needs a republish, not a simulation.
- Anything new `pages.py` reads off a season has to be in `state.json` and
  `SiteState`, or a republished page loses it.
- `data/history.json` on the live site is the only full copy of the day-by-day
  history. Never publish a build that could not read it.

### Notes by topic

Each file says why the code is the way it is, with the bug or the request behind
it. Read the one for the part you are changing before you change it.

| Changing | Read |
|---|---|
| The simulation, conference tournaments, the NCAA field | `.claude/rules/tournaments.md` |
| Loading games from ESPN | `.claude/rules/espn-data.md` |
| Pages, history, calendars, analytics, republishing | `.claude/rules/site.md` |

## Conventions

- **Shipping**: `main` is what the scheduled builds publish, so nothing goes
  straight to it. Work on a branch, open a pull request, and Kai decides when
  it merges. The `publish` skill has the steps.
- **Commits**: author Kai Goodsell <goodsellkai@gmail.com>, and no Claude
  co-author trailer. The `authorship` check on a pull request says if one
  slipped through.
- **Writing**: plain and short, in READMEs, comments, commit messages and UI
  text. No em dashes, no "comprehensive", no "seamlessly", no stock AI phrasing.
  Comments explain why, not what. Site text is direct and a little formal,
  without hedges, and does not describe what the reader can already see.
  Nothing on the site suggests the numbers are less than accurate.
- **Percentages** show to hundredths. A chance that rounds to nothing shows
  as `<0.01%`.
- **Tests and checks** run with a few thousand seasons, not millions. Do not
  benchmark unless asked.
- **Dev servers** on Kai's laptop go through `preview_start` and
  `.claude/launch.json`, never a backgrounded Bash process. Anywhere else, use
  the `verify-site` skill's `check_pages.py`, which serves and stops by itself.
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
