---
paths:
  - "src/cbbroot/web/**"
---

# The pages

- **Every published number passes a guard.** `export.py` refuses to publish if
  the field chances do not add up to 76.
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
