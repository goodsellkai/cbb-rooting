---
paths:
  - "src/cbbroot/data/**"
---

# ESPN's data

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
