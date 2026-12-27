---
paths:
  - "src/cbbroot/sim/**"
  - "src/cbbroot/config.py"
  - "src/cbbroot/data/conference_rules.py"
  - "src/cbbroot/data/season.py"
---

# Tournaments, the field and the bracket

- **One simulation serves every team.** Conditioning on a game's result is a
  slice of counts already collected, not a second run, which is why
  `cond_counts` is shaped `(games, metrics, teams)`. Only the next two weeks'
  games get the full table; every remaining game gets the split for its own
  two teams (`rem_home_cond`, `rem_away_cond`).
- **The kernel is compiled and cached by source hash.** Editing anything under
  `sim/` invalidates it and costs about a minute on the next run.
- **A tournament format must pair off evenly.** Each round's field is the new
  entrants plus the survivors, sorted by seed and paired best with worst,
  which reproduces fixed brackets and step ladders alike. `valid()` checks a
  format halves cleanly to one team, and `tests/test_formats.py` runs it over
  every conference at every size.
- **Ineligible teams.** `config.INELIGIBLE` lists teams still moving up to
  Division I. They play their conference tournament; if one wins, the
  runner-up takes the bid. Le Moyne is eligible from 2027.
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
