# CBB Rooting Guide

Which college basketball games help your team reach the NCAA tournament, and
by how much.

**[cbb.cfbroot.com](https://cbb.cfbroot.com/)**

The site simulates the rest of the season 200,000 times and reports, for every
game in the next two weeks, how much each result moves your team's odds.

## The idea

Each simulated season plays out every unplayed game, seeds and plays all 32
conference tournaments, rates every Division I team on the results the way
the committee does, picks and seeds the 76-team field, and plays the bracket.
Nothing about a season depends on which team you asked about, so one set of
simulations answers for all 365.

The same run also answers what each game is worth. Unplayed games are
simulated independently, so splitting the seasons by who won one game gives
that game's effect: the odds in the seasons where the home team won, against
the odds in the seasons where it lost. Both halves share the other games'
draws, so their difference is less noisy than two separate runs would be.

## Game outcomes

A game's margin is drawn from

    margin ~ Normal(rating gap + home court, sigma)

with home court 2.54 points and sigma 10.90 points. Home court is the average
home margin in the 3,357 conference games of 2025-26 played on a home floor;
a conference schedule sends each team home about as often as away, so the
teams' strengths cancel. Sigma is how far that season's 5,101 Division I
results land from a rating fitted to the whole season. The rating gap comes
from ESPN's BPI, and teams outside Division I are rated 25 points below
average.

BPI is not exactly right about a team, and its error persists: a team it
misjudges in November is misjudged in March. So each simulated season draws
one rating error per team and keeps it all season, with a spread of

    error(g)^2 = 2.0^2 + (4.0^2 - 2.0^2) * exp(-g / 12)

after g games played. BPI's spreads sat 2.6 points a team from the betting
market in this season's first week, which bounds the start from below.

## The committee

The committee reads team sheets, and the two numbers that decide most of
them are the NET and wins above bubble. Each simulated season computes both
from its own results.

**Margin rating.** The ratings that best explain every Division I margin after
home court, with margins capped at 25 points so a rout counts like a
comfortable win, and every team pulled toward average as if it had played one
more game against an average opponent. That is close to what the NET is built
from.

**Wins above bubble.** For each game, the chance a bubble team (the 54th in
the margin rating) would have won it, on the same floor, against the same
opponent. A team's wins above bubble is its wins
minus the sum of those chances.

**The seed list.** A team's place is its margin rating, plus 1.75 points for
each win above bubble, plus the committee's own judgment, a normal draw with
sd 1.8 points per team per season. The automatic bids go to the conference
tournament champions; the 44 best others are at large. The 12 lowest
automatic qualifiers and the 12 lowest at-large teams play the opening round,
and the field is snaked into four regions by seed line.

Backtested on 2024-26, rating every game up to Selection Sunday and giving the
automatic bids to the real champions, the model picks 105 of the committee's
108 at-large teams and puts each team 0.83 seed lines from where the committee
did on average. The committee's noise is the spread that makes the model's
selection chances match how often teams that far from the cut line really
got in.

## Conference races

Standings go by conference winning percentage. Ties go to head to head among
the tied teams, then their records against the teams highest in the
standings, in order, and then the rating, which stands in for whatever each
conference uses last.

Each conference tournament is played in the format it used in 2026, rebuilt
from that March's results: how many teams enter each round, worst seeds
first, and which rounds are on the better seed's floor. A conference that
changed size keeps its bracket's shape; one with no format to copy gets the
standard bracket, byes for the top seeds until the field is a power of two.
Every format is checked to pair off evenly to one champion.

Mercyhurst, West Georgia and New Haven are still moving up to Division I.
They play in their conference tournaments, but if one wins, the bid goes to
the runner-up.

## Turning simulations into a guide

For each game and each measure, the guide reports the probability if the home
team wins, the probability if it loses, and the difference. Each probability
is a Wilson interval; each difference is a Newcombe interval with a
two-proportion p-value. Every team's guide tests hundreds of games at once, so
the p-values go through Benjamini-Hochberg control at q = 0.05 within each
week, and a game is shown only when its swing survives.

A team's own games are always shown, with both results, for every game left
on its schedule.

## Tournaments

A conference tournament or NCAA tournament game joins the guide as soon as
both teams are known: its result is drawn with the rest of the season, and
the bracket uses that result when the two meet. So in Championship Week a
bubble team's page says which upsets to root against. From Selection Sunday
the real bracket is played, with every result kept, and a game's worth is
counted in title odds.

## The day before, and the season so far

Each update also plays the last day's games again from the morning before
them, so a finished game is valued the same way an upcoming one is: a team's
page lists the results that moved its odds, and the front page the results
that moved the field most. Each team's odds are kept day by day, which is the
line on its page and the front page's list of biggest moves.

Every team also has a calendar to subscribe to: its own games and the other
games worth most to it, each with the side to root for.

## Sim a season

The site also plays out single simulated seasons: the rest of the regular
season, every conference tournament, Selection Sunday with the first teams
left out, and the whole bracket from the opening round to the title game.
Each one is a draw from the same distribution the odds come from.

## Running it

```bash
pip install -e .
cbbroot serve                          # a small build on 127.0.0.1:8000
cbbroot guide --team Duke              # one team's odds in the terminal
cbbroot export --out site              # the whole site, 200,000 seasons
pytest -q
```

Everything comes from ESPN's public scoreboard, standings, power index and
polls, cached on disk. No key is needed.
