"""Every page's HTML, as strings.

The build writes each page whole, so a crawler and a reader without
JavaScript see the numbers. On a team page the script then takes over the
parts that change with the measure picked: the bracket path, the team's own
games, the week's slate and the charts.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
from urllib.parse import quote

from .history import eastern_today
from .payload import slug

SITE_URL = (os.environ.get("CBBROOT_SITE_URL") or "https://cbb.cfbroot.com").rstrip("/")
SITE_NAME = "CBB Rooting Guide"
# Other names the site goes by, for the site name Google shows.
ALT_NAMES = ["College Basketball Rooting Guide", "cbbroot"]
FOOTBALL = ("CFB Rooting Guide", "https://cfbroot.com/")
# Where questions go: the privacy page.
CONTACT = "goodsellkai@gmail.com"

# Google Analytics, for the ad networks that ask for its numbers. Off until a
# build is given the property's id (CBBROOT_GA_ID, the repository's GA_ID).
GA_ID = os.environ.get("CBBROOT_GA_ID", "").strip()
# Where analytics cookies need consent first: the EU, Iceland, Liechtenstein,
# Norway, the United Kingdom and Switzerland. There it runs without them,
# which is what lets the site go without a consent banner.
GA_NO_COOKIES = ("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT "
                 "RO SK SI ES SE IS LI NO GB CH").split()


def ga_tag() -> str:
    """The Analytics tag for a page's head, or nothing while it is off.
    Opening any page with ``?me`` stops that browser being counted, so Kai's
    own visits stay out of the numbers; ``?me=off`` counts it again."""
    if not re.fullmatch(r"G-[A-Z0-9]+", GA_ID):
        return ""
    denied = "ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'"
    return (f'<script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}">'
            "</script>\n<script>window.dataLayer=window.dataLayer||[];"
            "function gtag(){dataLayer.push(arguments);}"
            "(function(){var q=location.search;try{"
            "if(/[?&]me=off\\b/.test(q))localStorage.removeItem('cbbroot.me');"
            "else if(/[?&]me\\b/.test(q))localStorage.setItem('cbbroot.me','1');"
            f"if(localStorage.getItem('cbbroot.me'))window['ga-disable-{GA_ID}']=true;"
            "}catch(e){}"
            f"gtag('consent','default',{{{denied},analytics_storage:'denied',"
            f"region:{json.dumps(GA_NO_COOKIES, separators=(',', ':'))}}});"
            f"gtag('consent','default',{{{denied},analytics_storage:'granted'}});"
            f"gtag('js',new Date());gtag('config','{GA_ID}');}})();</script>\n")
AUTHOR = {"@type": "Person", "name": "Kai Goodsell", "url": "https://github.com/goodsellkai"}

# The steps of a team's season, in the order it reaches them, with the short
# name each wears on the bracket path.
PATH = [
    ("make_field", "Make the field"),
    ("reach_r32", "Round of 32"),
    ("reach_s16", "Sweet 16"),
    ("reach_e8", "Elite Eight"),
    ("reach_f4", "Final Four"),
    ("reach_final", "Title game"),
    ("win_title", "Champion"),
]
SEED_PATH = [
    ("one_seed", "1 seed"),
    ("top4_seed", "Top-4 seed"),
    ("at_large", "At-large bid"),
]
CONF_PATH = [
    ("win_reg_season", "Regular season"),
    ("conf_top4", "Top-4 seed"),
    ("win_conf_tourney", "Tournament"),
]

e = html.escape


def pct(x, digits: int = 2, zero: bool = False) -> str:
    """A chance as a percentage. One that rounds to nothing reads as under the
    smallest step shown, since a simulation cannot rule a thing out; ``zero``
    lets a true zero through, for a measure the results have settled."""
    if x is None:
        return "-"
    x = float(x)
    step = 10 ** -digits
    if abs(100 * x) < step / 2 and not (zero and x == 0):
        return f"<{step:.{digits}f}%"
    if 100 * x > 100 - step / 2 and x < 1:
        return f">{100 - step:.{digits}f}%"
    return f"{100 * x:.{digits}f}%"


def sims(n: int) -> str:
    return f"{n / 1e6:g} million" if n >= 1_000_000 else f"{n:,}"


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def rec(w: int, l: int) -> str:
    return f"{w}-{l}"


def record(state, idx) -> tuple[int, int, int, int]:
    """Wins, losses, conference wins and losses so far."""
    w = l = cw = cl = 0
    for g in state.games:
        if g["status"] == 0 or idx not in (g["home_idx"], g["away_idx"]):
            continue
        won = (g["home_idx"] == idx) == (g["status"] == 1)
        w, l = w + won, l + (not won)
        if g["conference_game"]:
            cw, cl = cw + won, cl + (not won)
    return w, l, cw, cl


def dark_logo(url: str) -> str:
    """ESPN's version of a logo drawn for a dark background."""
    return url.replace("/teamlogos/ncaa/500/", "/teamlogos/ncaa/500-dark/")


def logo(team, size: int = 22) -> str:
    if team.logo:
        dark = dark_logo(team.logo)
        src = (f'<source srcset="{e(dark)}" media="(prefers-color-scheme: dark)">'
               if dark != team.logo else "")
        return (f'<picture>{src}<img class="lg" src="{e(team.logo)}" alt="" width="{size}" '
                f'height="{size}" loading="lazy"></picture>')
    return f'<span class="lg nolg" style="width:{size}px;height:{size}px"></span>'


def team_link(team, depth: int = 0, with_logo: bool = True) -> str:
    pre = "../" * depth
    if not team.is_d1:
        return e(team.school)
    art = logo(team) if with_logo else ""
    return f'<a class="tl" href="{pre}team/{slug(team.school)}/">{art}<span>{e(team.school)}</span></a>'


# Page shell pieces

def head(title: str, desc: str, url: str, ld: list | None = None, card: str | None = None,
         index: bool = True) -> str:
    card = card or f"{SITE_URL}/card/site.png"
    blocks = "".join(
        f'<script type="application/ld+json">{json.dumps(b, separators=(",", ":"))}</script>\n'
        for b in (ld or []))
    robots = ('<meta name="robots" content="index, follow, max-image-preview:large">\n'
              f'<link rel="canonical" href="{url}">' if index
              else '<meta name="robots" content="noindex">')
    return f"""<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
{robots}
<meta property="og:type" content="website">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{e(card)}">
<meta name="twitter:card" content="summary_large_image">
{blocks}{ga_tag()}"""


def website_ld() -> dict:
    """The site's name, for the line above a search result. Google takes it
    from the home page."""
    return {"@context": "https://schema.org", "@type": "WebSite", "name": SITE_NAME,
            "alternateName": ALT_NAMES, "url": SITE_URL + "/"}


def page_ld(title: str, desc: str, url: str) -> dict:
    return {"@context": "https://schema.org", "@type": "WebPage", "name": title,
            "description": desc, "url": url, "isPartOf": {"@type": "WebSite",
            "name": SITE_NAME, "url": SITE_URL + "/"},
            "dateModified": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}


def crumbs(trail) -> dict:
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i, "name": n, "item": u}
                                for i, (n, u) in enumerate(trail, 1)]}


def faq_ld(pairs) -> dict:
    import re
    return {"@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q,
                            "acceptedAnswer": {"@type": "Answer",
                                               "text": re.sub(r"<[^>]+>", "", a)}}
                           for q, a in pairs]}


def faq_html(pairs) -> str:
    items = "".join(f"<dt>{e(q)}</dt><dd>{a}</dd>" for q, a in pairs)
    return f'<section class="faq"><h2>Questions</h2><dl>{items}</dl></section>'


def to_eastern(t: dt.datetime) -> dt.datetime:
    """A UTC time on the East Coast's clock: four hours back from the second
    Sunday in March to the first in November, five otherwise."""
    def sunday(month, nth):
        d = dt.date(t.year, month, 1)
        d += dt.timedelta(days=(6 - d.weekday()) % 7 + 7 * (nth - 1))
        return dt.datetime(d.year, d.month, d.day, 7, tzinfo=dt.timezone.utc)
    summer = sunday(3, 2) <= t < sunday(11, 1) - dt.timedelta(hours=1)
    return t - dt.timedelta(hours=4 if summer else 5)


def tip_eastern(g) -> str:
    """A game's tip time, Eastern, or nothing while ESPN has none set."""
    if not g.get("time_set") or not g.get("start_date"):
        return ""
    t = to_eastern(dt.datetime.fromisoformat(g["start_date"].replace("Z", "+00:00")))
    return f"{t.hour % 12 or 12}:{t:%M} {'PM' if t.hour >= 12 else 'AM'} Eastern"


def updated_line(state, n_sims: int) -> str:
    now = to_eastern(dt.datetime.now(dt.timezone.utc))
    hour = now.hour % 12 or 12
    return (f'<p class="stamp">Updated {now:%B} {now.day}, {hour}:{now:%M} '
            f'{"PM" if now.hour >= 12 else "AM"} Eastern, from {sims(n_sims)} simulated seasons.</p>')


# Bits of charts drawn in HTML

def bar(p: float, cls: str = "") -> str:
    w = max(0.0, min(1.0, float(p or 0)))
    return f'<span class="bar {cls}"><i style="width:{100 * w:.2f}%"></i></span>'


def odds_cell(p, strong=False, zero=False) -> str:
    v = pct(p, 2, zero)
    inner = f"<b>{v}</b>" if strong else v
    return f'<td class="num oc">{bar(p)}<span>{inner}</span></td>'


# The front page

def measure_words(state) -> str:
    """What a game's worth is counted in: the field until the bracket is
    out, the title after."""
    return "title odds" if getattr(state, "bracket", None) else "NCAA odds"


def home_body(state, league, proj, stakes, n_sims, lastnight=None, movers=None) -> str:
    by = {t.idx: t for t in state.teams}
    fixed = bool(getattr(state, "bracket", None))
    rows = sorted(league, key=lambda r: -r["p"]["win_title"])[:10]
    top = max(r["p"]["win_title"] for r in rows) or 1
    title = "".join(
        f'<li>{team_link(by[r["idx"]])}<span class="hb"><i style="width:{100 * r["p"]["win_title"] / top:.1f}%;'
        f'--c:{e(by[r["idx"]].color or "#4e6a82")}"></i></span>'
        f'<b>{pct(r["p"]["win_title"])}</b></li>' for r in rows)

    # The next day with games: today's, or the first after it.
    today = eastern_today().isoformat()
    days = sorted({s["game"]["day"] for s in stakes if s["game"]["day"] >= today})
    upcoming = ""
    if days:
        day = days[0]
        todays = [s for s in stakes if s["game"]["day"] == day][:8]
        when = ("Today's" if day == today else
                f"{dt.date.fromisoformat(day):%A}'s")
        upcoming = f"""<section class="block">
  <div class="bh"><h2>{when} biggest games</h2><a href="this-week/">The whole week</a></div>
  {stakes_list(state, todays, depth=0)}
</section>"""

    last = ""
    if lastnight and lastnight.get("stakes"):
        d = dt.date.fromisoformat(lastnight["day"])
        label = "Last night" if (dt.date.fromisoformat(today) - d).days == 1 else f"{d:%A}"
        last = f"""<section class="block">
  <div class="bh"><h2>{label}'s results that mattered</h2></div>
  {stakes_list(state, lastnight["stakes"][:6], depth=0, past=True)}
</section>"""

    moves = ""
    if movers and (movers.get("up") or movers.get("down")):
        since = dt.date.fromisoformat(movers["since"])
        slugs = {slug(t.school): t for t in state.d1_teams}

        biggest = max([abs(m["change"]) for m in movers.get("up", []) + movers.get("down", [])] + [1e-6])

        def col(items, name):
            lis = ""
            for m in items:
                t = slugs.get(m["team"])
                if not t:
                    continue
                now, ch = m["now"], m["change"]
                lis += (f'<li>{team_link(t)}<span class="chg {"up" if ch > 0 else "down"}">{pts(ch)}</span>'
                        f'<span class="mvt" aria-hidden="true" title="{e(t.school)}: {pct(now - ch)} to {pct(now)}">'
                        f'<i style="width:{100 * abs(ch) / biggest:.1f}%"></i></span>'
                        f'<b>{pct(now)}</b></li>')
            return (f'<div class="mvcol {"up" if name == "Up" else "down"}"><h3>{name}</h3><ol>{lis}</ol></div>'
                    if lis else "")
        what = "title odds" if fixed else "NCAA tournament odds"
        moves = f"""<section class="block">
  <div class="bh"><h2>Biggest moves since {since:%A}</h2></div>
  <div class="movers">{col(movers.get("up", []), "Up")}{col(movers.get("down", []), "Down")}</div>
  <p class="note">Change in {what} since the last update on {since:%B} {since.day}.</p>
</section>"""

    bubble = "" if fixed else f"""<section class="block">
  <div class="bh"><h2>The bubble</h2><a href="bubble/">Bubble watch</a></div>
  {bubble_strip(state, proj, league, depth=0)}
</section>"""
    headline = ("Who to root for, all the way to the title." if fixed
                else "Who to root for, all the way to March.")
    lede = ("Pick your team. Every game left gets a side to root for and what it is worth to "
            "your team's title odds." if fixed else
            "Pick your team. Every game this week gets a side to root for and what it is worth "
            "to your team's NCAA tournament odds.")
    return f"""<section class="block mine" id="mine" hidden></section>
<section class="hero">
  <div class="hero-text">
    <h1>{headline}</h1>
    <p>{lede}</p>
    <label class="pick" for="hero-find"><span>Your team</span>
      <input id="hero-find" class="find-input" data-go="1" type="search" autocomplete="off" placeholder="Search 365 teams" aria-label="Find your team"></label>
    {quick_picks(state)}
  </div>
  <figure class="hero-fig"><figcaption>Who wins it all</figcaption><ol class="title-odds">{title}</ol></figure>
</section>
{updated_line(state, n_sims)}
{upcoming}
{last}
{moves}
{bubble}
<section class="block">
  <div class="bh"><h2>Conferences</h2><a href="conferences/">All 32</a></div>
  {conference_cards(state, league, depth=0, limit=8)}
</section>"""


def quick_picks(state, n: int = 12) -> str:
    """The poll's top teams as logos, for a reader who has not picked yet."""
    by = {t.idx: t for t in state.teams}
    ap = sorted(((r, i) for i, r in (state.polls.get("ap") or {}).items() if i in by))[:n]
    if not ap:
        return ""
    items = "".join(f'<a href="team/{slug(by[i].school)}/" title="{e(by[i].school)}, AP {r}">'
                    f'{logo(by[i], 30)}<span class="sr">{e(by[i].school)}</span></a>' for r, i in ap)
    return f'<div class="quick"><span>Or start with the AP top {len(ap)}</span><div class="qp">{items}</div></div>'


def pts(x: float) -> str:
    """A change in a chance, in percentage points, signed."""
    v = 100 * float(x)
    return f"{'+' if v >= 0 else '-'}{abs(v):.2f}"


def fan_chip(t, x: float, depth: int) -> str:
    """A team with something riding on a game, and how much."""
    return (f'<a class="fan" href="{"../" * depth}team/{slug(t.school)}/" '
            f'data-note="{abs(x):.1f} points of its odds ride on this game">{logo(t, 14)}<span>{e(t.abbreviation or t.school)}</span>'
            f'<b>{abs(x):.1f}</b></a>')


def stakes_list(state, stakes, depth: int, past: bool = False, by_day: bool = False) -> str:
    """Games and what each is worth, as charts. Before a game: each side's
    gain from winning, a bar out from the centre, and the other teams riding
    on it under the side they want. After: the result, and who it moved."""
    by = {t.idx: t for t in state.teams}
    if not stakes:
        return '<p class="empty">No games left this week.</p>'
    items = ""
    top = max([abs(x) for s in stakes for i, x in s["movers"]
               if i in (s["game"]["home_idx"], s["game"]["away_idx"])] + [5.0])
    if by_day:
        # A week: each day under its heading, the biggest games first.
        stakes = sorted(stakes, key=lambda s: (s["game"]["day"], -s["places"]))
    day = None
    for s in stakes:
        g = s["game"]
        if by_day and g["day"] != day:
            day = g["day"]
            d = dt.date.fromisoformat(day)
            items += f'<li class="dayh">{d:%A}, {d:%B} {d.day}</li>'
        when = "" if by_day else e(day_label(g))
        hi, ai = g["home_idx"], g["away_idx"]
        h, a = by[hi], by[ai]
        d = dict(s["movers"])
        if past and g["status"] != 0:
            home_won = g["status"] == 1
            w, l = (h, a) if home_won else (a, h)
            ws, ls = ((g["home_points"], g["away_points"]) if home_won
                      else (g["away_points"], g["home_points"]))
            ph = s.get("p_home")
            chips = ""
            for i, x in s["movers"]:
                if ph is None:
                    break
                ch = (1 - ph) * x if home_won else -ph * x
                if abs(ch) >= 0.05:
                    t = by[i]
                    chips += (f'<a class="mvchip {"up" if ch > 0 else "down"}" href="{"../" * depth}team/'
                              f'{slug(t.school)}/">{logo(t, 14)}<span>{e(t.abbreviation or t.school)}</span>'
                              f'<b>{"+" if ch > 0 else "-"}{abs(ch):.1f}</b></a>')
            items += (f'<li class="res"><div class="rs">{team_link(w, depth)}<b class="score">{ws}-{ls}</b>'
                      f'<span class="at">over</span>{team_link(l, depth)}</div>'
                      f'<div class="mvchips">{chips}</div></li>')
            continue
        ph = g["pwin_home"] if g["pwin_home"] == g["pwin_home"] else 0.5
        sw_a, sw_h = abs(d.get(ai, 0.0)), abs(d.get(hi, 0.0))
        fans = {hi: [], ai: []}
        for i, x in s["movers"]:
            if i not in (hi, ai) and abs(x) >= 0.5:
                fans[hi if x > 0 else ai].append(fan_chip(by[i], x, depth))
        tv = f'<span class="tv">{e(g.get("broadcast") or "")}</span>' if g.get("broadcast") else ""
        at = "vs" if g["neutral"] else "at"
        bar = lambda v: f"{min(100.0, 100 * v / top):.1f}%"
        items += (
            f'<li class="bf"><div class="bf-when"><time data-tip="{e(g.get("start_date") or "")}">'
            f'{when}</time>{tv}</div>'
            f'<div class="bf-a">{team_link(a, depth)}<span class="bf-p" title="{e(a.school)}: '
            f'{pct(1 - ph)} to win">{pct(1 - ph, 0)}</span></div>'
            f'<div class="bf-bars" title="Points of tournament odds a win is worth: {e(a.school)} '
            f'{sw_a:.1f}, {e(h.school)} {sw_h:.1f}">'
            f'<span class="bf-l"><b>{sw_a:.1f}</b><i style="width:{bar(sw_a)}"></i></span>'
            f'<span class="bf-at">{at}</span>'
            f'<span class="bf-r"><i style="width:{bar(sw_h)}"></i><b>{sw_h:.1f}</b></span></div>'
            f'<div class="bf-h">{team_link(h, depth)}<span class="bf-p" title="{e(h.school)}: '
            f'{pct(ph)} to win">{pct(ph, 0)}</span></div>'
            f'<div class="bf-fa">{"".join(fans[ai][:2])}</div><div class="bf-fh">{"".join(fans[hi][:2])}</div>'
            f'</li>')
    key = ("" if past else
           '<p class="bfkey">Points of NCAA odds a win is worth to each side, and other teams with '
           'a stake under the side they want.</p>')
    return f'{key}<ol class="stakes{" past" if past else ""}">{items}</ol>'


def day_label(g) -> str:
    d = dt.date.fromisoformat(g["day"])
    return f"{d:%a} {d:%b} {d.day}"


def bubble_strip(state, proj, league, depth: int, seeds: dict | None = None) -> str:
    """The teams either side of the cut line if the season ended today, each
    with its chance of making the field, and who crossed it since the day
    before when that is known."""
    by = {t.idx: t for t in state.teams}
    odds = {r["idx"]: r["p"]["make_field"] for r in league}
    moves = (seeds or {}).get("moves") or {}
    dropped = set((seeds or {}).get("out") or [])

    def tag(t):
        s = slug(by[t].school)
        if moves.get(s) == "new":
            return ' <span class="sdmv up" title="New to the field">new</span>'
        if s in dropped:
            return ' <span class="sdmv dn" title="Out of the field">out</span>'
        return ""

    def side(groups):
        out = ""
        for name, ts in groups:
            out += f'<li class="grp">{name}</li>'
            for t in ts:
                p = odds.get(t) or 0.0
                out += (f'<li><span class="lnm">{team_link(by[t], depth)}{tag(t)}</span>'
                        f'<span class="lb" title="{e(by[t].school)} makes the field in {pct(p)} of seasons">'
                        f'<i style="width:{100 * p:.1f}%">'
                        f'</i></span><b>{pct(p)}</b></li>')
        return out
    return (f'<div class="ladder"><ol class="lin">{side([("Last four byes", proj["last_byes"]), ("Last four in", proj["last_in"])])}</ol>'
            f'<div class="cut" aria-hidden="true"><span>Cut line</span></div>'
            f'<ol class="lout">{side([("First four out", proj["first_out"]), ("Next four out", proj["next_out"])])}</ol></div>'
            f'<p class="note">The field if the season ended today. Bars are each team\'s chance of '
            f'making it.</p>')


def conf_card(state, conf, league, depth: int, big: bool = False) -> str:
    """A conference at a glance: the NCAA bids it can expect, and who takes
    its automatic one, as a bar split into each contender's share in its own
    colour."""
    by = {t.idx: t for t in state.teams}
    rows = sorted((r for r in league if r["conference"] == conf.name),
                  key=lambda r: -r["p"]["win_conf_tourney"])
    if not rows:
        return ""
    bids = sum(r["p"]["make_field"] for r in rows)
    top = [r for r in rows if r["p"]["win_conf_tourney"] >= 0.04][:4] or rows[:1]
    rest = max(0.0, 1.0 - sum(r["p"]["win_conf_tourney"] for r in top))
    segs = "".join(
        f'<i style="flex:{r["p"]["win_conf_tourney"]:.4f};--c:{e(by[r["idx"]].color or "#4e6a82")}" '
        f'title="{e(r["team"])} {pct(r["p"]["win_conf_tourney"])}"></i>' for r in top)
    if rest > 0.005:
        segs += f'<i class="rest" style="flex:{rest:.4f}" title="Anyone else {pct(rest)}"></i>'
    leads = "".join(
        f'<span>{logo(by[r["idx"]], 18)}<b>{pct(r["p"]["win_conf_tourney"], 0)}</b></span>' for r in top[:3])
    if big:
        leads = "".join(
            f'<span style="flex:{r["p"]["win_conf_tourney"]:.4f}">{logo(by[r["idx"]], 18)}'
            f'<em>{e(by[r["idx"]].abbreviation or r["team"])}</em><b>{pct(r["p"]["win_conf_tourney"], 0)}</b></span>'
            for r in top)
        if rest > 0.005:
            leads += f'<span class="rest" style="flex:{rest:.4f}"><em>Others</em><b>{pct(rest, 0)}</b></span>'
    head = (f'<b class="cc-n">{e(conf.name)}</b>' if not big else "")
    inner = (f'<div class="cc-h">{head}<span class="cc-bids"><em>{bids:.1f}</em> '
             f'{"bid" if round(bids, 1) == 1.0 else "bids"}</span></div>'
             f'<div class="cc-bar" role="img" aria-label="Chance of winning the {e(conf.name)} '
             f'tournament">{segs}</div><div class="cc-lead">{leads}</div>')
    if big:
        return f'<div class="ccard big">{inner}<p class="cc-note">Bids: how many of its teams make the field, on average. Bar: who takes the automatic bid.</p></div>'
    return f'<a class="ccard" href="{"../" * depth}conference/{slug(conf.name)}/">{inner}</a>'


def conference_cards(state, league, depth: int, limit: int | None = None) -> str:
    """Every conference's card, the ones sending the most teams first."""
    bids = {c.name: sum(r["p"]["make_field"] for r in league if r["conference"] == c.name)
            for c in state.conferences}
    confs = sorted(state.conferences, key=lambda c: (-bids[c.name], c.name))
    if limit:
        confs = confs[:limit]
    return f'<div class="ccards">{"".join(conf_card(state, c, league, depth) for c in confs)}</div>'


def conference_grid(state, league, depth: int) -> str:
    by = {t.idx: t for t in state.teams}
    pre = "../" * depth
    items = ""
    for c in sorted(state.conferences, key=lambda c: c.name):
        rows = sorted((r for r in league if r["conference"] == c.name),
                      key=lambda r: -r["p"]["win_conf_tourney"])
        if not rows:
            continue
        lead = rows[0]
        p = lead["p"]["win_conf_tourney"]
        note = "champion" if p >= 0.99995 else pct(p)
        items += (f'<li><a href="{pre}conference/{slug(c.name)}/"><b>{e(c.name)}</b>'
                  f'<span>{logo(by[lead["idx"]], 18)}{e(lead["team"])} {note}</span></a></li>')
    return f'<ul class="confs">{items}</ul>'


# Team pages

def team_head(state, team, payload, card=None, proj=None) -> str:
    h = payload["headline"]
    w, l, cw, cl = record(state, team.idx)
    url = f"{SITE_URL}/team/{slug(team.school)}/"
    # Worded as the searches that find a team are: a question about making
    # the tournament, with no number that could go stale in a search result.
    in_field = h["make_field"]["p"] >= 0.9999
    if getattr(state, "bracket", None) and in_field:
        title = (f"{team.school} in the {state.year} NCAA tournament: chances to reach the "
                 f"Sweet 16, Final Four and title")
        desc = (f"{team.school} reaches the Sweet 16 in {pct(h['reach_s16']['p'])} and wins the "
                f"title in {pct(h['win_title']['p'])} of {sims(payload['n_sims'])} simulations "
                f"of the rest of the tournament, and which games to root for.")
    else:
        still = "still " if state.today.month in (2, 3) and h["make_field"]["p"] < 0.5 else ""
        title = (f"Will {team.school} {still}make the NCAA tournament? {state.year} chances, "
                 f"seed, who to root for")
        desc = (f"{team.school}'s chance of making the NCAA tournament is "
                f"{pct(h['make_field']['p'])} at {w}-{l}, from {sims(payload['n_sims'])} "
                f"simulated seasons. Its projected seed, what it needs and which games to "
                f"root for.")
    page = page_ld(title, desc, url)
    page["about"] = {"@type": "SportsTeam", "name": team.name, "sport": "Basketball",
                     "memberOf": {"@type": "SportsOrganization", "name": team.conference}}
    return head(title, desc, url, card=card, ld=[
        page, crumbs([(SITE_NAME, SITE_URL + "/"),
                      (team.conference, f"{SITE_URL}/conference/{slug(team.conference)}/"),
                      (team.school, url)]),
        faq_ld(team_questions(state, team, payload, plain=True, proj=proj))])


def bracket_path(h, conference: str = "") -> str:
    """A team's season drawn as a bracket: each step a round it reaches with
    its chance, joined to the next. Seeding and the conference race sit
    under it as chips; any of them switches the guide."""
    steps = ""
    for m, label in PATH:
        p = h[m]["p"]
        steps += (f'<button type="button" class="step" data-m="{m}" style="--p:{p:.4f}" '
                  f'aria-pressed="false"><span class="sl">{label}</span>'
                  f'<span class="sp">{pct(p)}</span><span class="line"></span></button>')

    def chips(items, zero):
        return "".join(
            f'<button type="button" class="chip" data-m="{m}" aria-pressed="false">'
            f'<span>{label}</span><b>{pct(h[m]["p"], zero=zero)}</b></button>'
            for m, label in items)
    return (f'<div class="path" role="group" aria-label="Measure the guide by">{steps}</div>'
            f'<div class="chips"><div class="cgroup" role="group" aria-label="Seeding">'
            f'<span class="cg">Seeding</span>{chips(SEED_PATH, False)}</div>'
            f'<div class="cgroup" role="group" aria-label="{e(conference or "Conference")}">'
            f'<span class="cg">{e(conference or "Conference")}</span>{chips(CONF_PATH, True)}</div></div>')


def band_tone(color: str | None) -> tuple[str, str]:
    """A team's colour, and whether white or dark text reads better on it."""
    c = (color or "#4e6a82").lstrip("#")
    try:
        rgb = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    except ValueError:
        c, rgb = "4e6a82", [0.306, 0.416, 0.51]
    lin = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
    lum = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    white, dark = 1.05 / (lum + 0.05), (lum + 0.05) / 0.065
    return f"#{c}", ("on-dark" if white >= dark else "on-light")


def plate(team, size: int) -> str:
    """A logo on a white tile, so it reads on any team's colour."""
    img = (f'<img src="{e(team.logo)}" alt="" width="{size}" height="{size}" loading="lazy">'
           if team.logo else f'<span class="ab">{e((team.abbreviation or team.school)[:4])}</span>')
    return f'<span class="pl">{img}</span>'


def season_strip(state, team, played_max: int = 14, ahead_max: int = 3) -> str:
    """The season so far as opponents' logos, a W or an L under each, then
    the next few games faded."""
    by = {t.idx: t for t in state.teams}
    mine = sorted((g for g in state.games if team.idx in (g["home_idx"], g["away_idx"])),
                  key=lambda g: g.get("start_date") or g["day"])
    played = [g for g in mine if g["status"] != 0][-played_max:]
    ahead = [g for g in mine if g["status"] == 0][:ahead_max]
    items = ""
    for g in played + ahead:
        home = g["home_idx"] == team.idx
        opp = by[g["away_idx"] if home else g["home_idx"]]
        where = "vs" if home or g["neutral"] else "at"
        d = dt.date.fromisoformat(g["day"])
        if g["status"] != 0:
            won = home == (g["status"] == 1)
            us, them = ((g["home_points"], g["away_points"]) if home
                        else (g["away_points"], g["home_points"]))
            label = f"{'W' if won else 'L'} {us}-{them} {where} {opp.school}"
            items += (f'<li class="{"w" if won else "l"}" title="{e(label)}">{plate(opp, 20)}'
                      f'<b aria-hidden="true">{"W" if won else "L"}</b><span class="sr">{e(label)}</span></li>')
        else:
            label = f"{d:%b} {d.day} {where} {opp.school}"
            items += (f'<li class="next" title="{e(label)}">{plate(opp, 20)}'
                      f'<b aria-hidden="true">{d.month}/{d.day}</b><span class="sr">{e(label)}</span></li>')
    return f'<ol class="strip" aria-label="The season">{items}</ol>' if items else ""


def team_body(state, team, payload) -> str:
    h = payload["headline"]
    w, l, cw, cl = record(state, team.idx)
    rank = team.bpi_rank
    poll = state.polls.get("ap", {}).get(team.idx)
    conf_slug = slug(team.conference)
    meta = [f'<b>{rec(w, l)}</b>&nbsp;({rec(cw, cl)}&nbsp;<a href="../../conference/{conf_slug}/">'
            f'{e(team.conference)}</a>)']
    if poll:
        meta.append(f"<b>AP {poll}</b>")
    if rank:
        meta.append(f"BPI {ordinal(rank)}")
    if not team.eligible:
        meta.append("Not eligible for the NCAA tournament this season")
    color, tone = band_tone(team.color)
    return f"""<section class="team band {tone}" style="--team:{e(color)}" data-slug="{slug(team.school)}" data-idx="{team.idx}">
  <div class="band-top">
    <div class="band-id">
      <span class="crest">{plate(team, 52)}</span>
      <div class="band-name">
        <h1>{e(team.school)}</h1>
        <p class="meta">{"".join(f"<span>{m}</span>" for m in meta)}</p>
        {season_strip(state, team)}
      </div>
    </div>
    <aside class="nextup" id="nextup" aria-live="polite" hidden></aside>
  </div>
  {bracket_path(h, team.conference)}
  <p class="today" id="today" aria-live="polite" hidden></p>
</section>
<div class="cols">
  <div class="main-col">
    <section class="block" id="last" hidden><div class="bh"><h2 id="last-title">Last night</h2><span class="key" id="last-key"></span></div><ol id="last-list" class="lastn"></ol></section>
    <section class="block" id="needs"><div class="bh"><h2>What {e(team.school)} needs</h2><span class="key" id="needs-key"></span></div><div id="needs-list" class="needs"></div></section>
    <section class="block" id="slate"><div class="bh"><h2 id="slate-title">Who to root for</h2><div class="seg" id="weekseg" role="group" aria-label="Week"></div></div><div id="slate-list"></div>
      {calendar_links(team)}</section>
  </div>
  <aside class="rail">
    <section class="block" id="hist" hidden><div class="bh"><h2>This season</h2><span class="key" id="hist-key"></span></div><div id="hist-chart"></div></section>
    <section class="block" id="seeds"><div class="bh"><h2>Projected seed</h2></div><div id="seed-chart"></div></section>
    <section class="block" id="records"><div class="bh"><h2>By final record</h2></div><div id="rec-chart"></div></section>
    <section class="block" id="race"><div class="bh"><h2>{e(team.conference)} race</h2><a href="../../conference/{conf_slug}/">Full race</a></div><div id="race-table"></div></section>
  </aside>
</div>"""


def calendar_links(team) -> str:
    """Subscribe links for the team's calendar: its games and the games to
    root for, kept current by the calendar app itself."""
    host = SITE_URL.split("//", 1)[-1]
    feed = f"{host}/team/{slug(team.school)}/calendar.ics"
    google = "https://calendar.google.com/calendar/render?cid=" + quote(f"webcal://{feed}", safe="")
    return (f'<p class="cal">Put {e(team.school)}\'s games and the games to root for in your '
            f'calendar: <a href="webcal://{feed}">Apple or Outlook</a> '
            f'<a href="{google}" rel="noopener">Google</a> '
            f'<a href="https://{feed}">the file</a></p>')


def team_questions(state, team, payload, plain=False, proj=None):
    h = payload["headline"]
    school = team.school
    w, l, cw, cl = record(state, team.idx)
    lines = payload["lines"]
    best = max(range(1, 17), key=lambda k: lines[k]) if sum(lines[1:17]) > 0 else None
    out = [(f"Will {school} make the NCAA tournament, and what are its chances?",
            f"{e(school)} is {w}-{l} and makes the 76-team field in {pct(h['make_field']['p'])} "
            f"of {sims(payload['n_sims'])} simulated seasons: {pct(h['win_conf_tourney']['p'])} "
            f"by winning the {e(team.conference)} tournament and {pct(h['at_large']['p'])} on an "
            f"at-large bid.")]
    where = projected_text(state, team, proj)
    if where:
        out.append((f"Where is {school} in bracketology right now?", where))
    when = next_tip_text(state, team)
    if when:
        out.append((f"When does {school} play next?", when))
    nxt = next_game_text(state, team, payload)
    if nxt:
        out.append((f"What does {school} need to make the NCAA tournament?", nxt))
    root = rooting_text(state, team, payload)
    if root:
        out.append((f"Who should {school} fans root for this week?", root))
    if best and h["make_field"]["p"] >= 0.05:
        out.append((f"What seed will {school} get?",
                    f"Its likeliest line is a {best} seed, in "
                    f"{pct(lines[best])} of seasons. It is a top-4 seed in "
                    f"{pct(h['top4_seed']['p'])} and a 1 seed in {pct(h['one_seed']['p'])}."))
    out.append((f"Can {school} win the {team.conference} regular season?",
                f"It wins or shares the title in {pct(h['win_reg_season']['p'], zero=True)} "
                f"of seasons, and is a top-4 seed in the {e(team.conference)} tournament in "
                f"{pct(h['conf_top4']['p'], zero=True)}."))
    if h["make_field"]["p"] >= 0.01:
        out.append((f"What are {school}'s chances to make the Sweet 16 and the Final Four?",
                    f"It wins a game in the round of 64 in {pct(h['reach_r32']['p'])}, reaches "
                    f"the Sweet 16 in {pct(h['reach_s16']['p'])}, the Elite Eight in "
                    f"{pct(h['reach_e8']['p'])}, the Final Four in {pct(h['reach_f4']['p'])} "
                    f"and the title game in {pct(h['reach_final']['p'])}."))
        out.append((f"What are {school}'s national championship odds?",
                    f"{e(school)} wins the national title in {pct(h['win_title']['p'])} of "
                    f"{sims(payload['n_sims'])} simulated seasons."))
    last = record_text(state, team)
    out.append((f"What is {school}'s record this season?", last))
    out.append((f"How are {school}'s odds worked out?",
                f"The rest of the season is played out {sims(payload['n_sims'])} times from "
                f"ESPN's BPI ratings. Each simulated season is judged the way the committee "
                f"judges a real one, a margin rating and wins above bubble, and its field is "
                f"picked, seeded and played."))
    if plain:
        import re
        out = [(q, re.sub(r"<[^>]+>", "", a)) for q, a in out]
    return out


def projected_text(state, team, proj) -> str:
    """Where the team sits in the field if the season ended today."""
    if not proj or proj.get("fixed") or not team.eligible:
        return ""
    en = next((x for x in proj["entries"] if x["idx"] == team.idx), None)
    if en:
        bid = (f"the {e(team.conference)}'s automatic bid as its leader" if en["bid"] == "auto"
               else "an at-large bid")
        opening = ", playing in the opening round" if en["opening"] else ""
        return (f"If the season ended today, {e(team.school)} would be a {en['line']} seed, "
                f"No. {en['overall']} on the seed list, with {bid}{opening}. "
                f"<a href=\"../../bracketology/\">The whole projected bracket</a>.")
    if team.idx in proj["first_out"]:
        spot = "It is among the first four teams out."
    elif team.idx in proj["next_out"]:
        spot = "It is among the next four out."
    else:
        spot = ""
    return f"It would not be in the field if the season ended today. {spot}".strip()


def next_tip_text(state, team) -> str:
    """The team's next game: when, where, on what, and its chance."""
    games = sorted((g for g in state.games if g["status"] == 0
                    and team.idx in (g["home_idx"], g["away_idx"])),
                   key=lambda g: g.get("start_date") or g["day"])
    if not games:
        return ""
    g = games[0]
    home = g["home_idx"] == team.idx
    opp = state.teams[g["away_idx"] if home else g["home_idx"]]
    d = dt.date.fromisoformat(g["day"])
    if g["neutral"]:
        vs = f"plays {e(opp.school)} on a neutral court"
    elif home:
        vs = f"hosts {e(opp.school)}"
    else:
        vs = f"plays at {e(opp.school)}"
    tip = tip_eastern(g)
    tv = f" on {e(g['broadcast'])}" if g.get("broadcast") else ""
    ph = g.get("pwin_home")
    chance = ""
    if ph is not None and ph == ph:
        chance = f" Its chance of winning is {pct(ph if home else 1 - ph, 0)}."
    return (f"{e(team.school)} {vs} on {d:%A, %B} {d.day}{f' at {tip}' if tip else ''}{tv}."
            f"{chance}")


def rooting_text(state, team, payload) -> str:
    """This week's three games worth most to the team, the side to root for first."""
    h = payload["headline"]
    slate = payload.get("slate") or {}
    mets = slate.get("metrics") or []
    in_play = lambda m: 0.02 < h[m]["p"] < 0.98
    m = next((m for m in ("make_field", "top4_seed", "one_seed", "win_title")
              if m in mets and in_play(m)), None)
    if not m:
        return ""
    k = mets.index(m)
    games = {g["game_id"]: g for g in state.games}
    week = state.default_week()
    picks = []
    for r in slate.get("games", []):
        g = games.get(r["id"])
        if (not g or g["status"] != 0 or g["week"] != week
                or team.idx in (g["home_idx"], g["away_idx"])
                or r["h"][k] is None or r["a"][k] is None):
            continue
        d = r["h"][k] - r["a"][k]
        if abs(d) >= 0.0005:
            picks.append((abs(d), g, d))
    if not picks:
        return ""
    picks.sort(key=lambda x: -x[0])
    parts = []
    for size, g, d in picks[:3]:
        root, other = ((g["home_idx"], g["away_idx"]) if d > 0 else (g["away_idx"], g["home_idx"]))
        parts.append(f"{e(state.teams[root].school)} over {e(state.teams[other].school)} "
                     f"({100 * size:.2f} points)")
    words = {"make_field": "its chance of making the field", "top4_seed": "its chance of a top-4 seed",
             "one_seed": "its chance of a 1 seed", "win_title": "its title odds"}
    joined = ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]
    return (f"Root for {joined}. Those results move {words[m]} the most this week, and the "
            f"guide above has every game.")


def record_text(state, team) -> str:
    w, l, cw, cl = record(state, team.idx)
    played = sorted((g for g in state.games if g["status"] != 0
                     and team.idx in (g["home_idx"], g["away_idx"])),
                    key=lambda g: g.get("start_date") or g["day"])
    text = f"{e(team.school)} is {w}-{l}, {cw}-{cl} in the {e(team.conference)}."
    if played:
        g = played[-1]
        home = g["home_idx"] == team.idx
        opp = state.teams[g["away_idx"] if home else g["home_idx"]]
        won = home == (g["status"] == 1)
        us, them = ((g["home_points"], g["away_points"]) if home else (g["away_points"], g["home_points"]))
        d = dt.date.fromisoformat(g["day"])
        an = "an" if str(us)[0] == "8" or us in (11, 18) else "a"
        text += (f" Its last game was {an} {us}-{them} {'win' if won else 'loss'} "
                 f"{'against' if home or g['neutral'] else 'at'} {e(opp.school)} on {d:%B} {d.day}.")
    return text


def next_game_text(state, team, payload) -> str:
    """Its next game, and its chance of making the field after each result."""
    own = payload.get("own") or []
    if not own or payload["headline"]["make_field"]["p"] >= 0.995:
        return ""
    games = {g["game_id"]: g for g in state.games}
    mi = payload["metrics"].index("make_field")
    for o in own:
        g = games.get(o["id"])
        if not g or g["status"] != 0:
            continue
        home = g["home_idx"] == team.idx
        opp = state.teams[g["away_idx"] if home else g["home_idx"]]
        where = "against" if home or g["neutral"] else "at"
        d = dt.date.fromisoformat(g["day"])
        win, loss = o["win"][mi], o["loss"][mi]
        if win is None or loss is None:
            return ""
        return (f"Its next game is {where} {e(opp.school)} on {d:%A, %B} {d.day}. A win takes "
                f"its chance of making the field to {pct(win)}, a loss to {pct(loss)}. Its "
                f"page lists every game left with both results, and the other games to root "
                f"for this week.")
    return ""


def team_writeup(state, team, payload, proj=None) -> str:
    """The written page, under the app, which is what a crawler reads."""
    h = payload["headline"]
    w, l, cw, cl = record(state, team.idx)
    played = [g for g in state.games if g["status"] != 0
              and team.idx in (g["home_idx"], g["away_idx"])]
    by = {t.idx: t for t in state.teams}
    results = []
    for g in played[-12:]:
        mine = g["home_idx"] == team.idx
        opp = by[g["away_idx"] if mine else g["home_idx"]]
        won = mine == (g["status"] == 1)
        pts = (g["home_points"], g["away_points"]) if mine else (g["away_points"], g["home_points"])
        where = "vs" if mine or g["neutral"] else "at"
        results.append(f"<li>{'W' if won else 'L'} {pts[0]}-{pts[1]} {where} {team_link(opp, 2, False)}</li>")
    so_far = (f"<h2>{e(team.school)}'s results</h2><ul class=\"res\">{''.join(results)}</ul>"
              if results else "")
    return f"""<section class="writeup">
<h2>{e(team.school)} in {state.year}</h2>
<p>{e(team.school)} is {w}-{l} ({cw}-{cl} {e(team.conference)}). It makes the NCAA tournament in
{pct(h['make_field']['p'])} of {sims(payload['n_sims'])} simulated seasons, is a top-4 seed in
{pct(h['top4_seed']['p'])}, reaches the Final Four in {pct(h['reach_f4']['p'])} and wins the
national title in {pct(h['win_title']['p'])}, with {payload['expected_wins']:.1f} regular-season wins
projected.</p>
{so_far}
{faq_html(team_questions(state, team, payload, proj=proj))}
</section>"""


# Conference pages

def conference_head(state, conf, rows, n_sims, faq=None) -> str:
    url = f"{SITE_URL}/conference/{slug(conf.name)}/"
    title = (f"{conf.name} tournament {state.year}: bracket, seeding and odds to win the "
             f"automatic bid")
    lead = (f"{rows[0]['team']} wins the {conf.name} tournament in "
            f"{pct(rows[0]['p']['win_conf_tourney'])}. " if rows else "")
    desc = (f"{lead}Every {conf.name} team's chance to win the regular season and the "
            f"tournament and to make the NCAA field, from {sims(n_sims)} simulated seasons.")
    page = page_ld(title, desc, url)
    ld = [page, crumbs([(SITE_NAME, SITE_URL + "/"), ("Conferences", SITE_URL + "/conferences/"),
                        (conf.name, url)])]
    return head(title, desc, url, ld=ld + ([faq_ld(faq)] if faq else []))


def format_text(conf) -> str:
    entries = conf.fmt.entries
    n = sum(entries)
    members = len(conf.team_idxs)
    who = (f"All {n} teams play" if n == members else f"The top {n} of its {members} teams play")
    if len(entries) == 1:
        how = "in one bracket, with no byes"
    else:
        parts = []
        seed = n
        for r, k in enumerate(entries):
            lo, hi = seed - k + 1, seed
            seed -= k
            parts.append(f"seeds {lo}-{hi} start in round {r + 1}" if lo != hi
                         else f"seed {lo} starts in round {r + 1}")
        how = "; ".join(reversed(parts))
    where = (" Early rounds are at the better seed's gym." if conf.fmt.hosted else "")
    note = (" Its format here is last season's resized to this season's membership."
            if conf.fmt.estimated else "")
    return f"{who} in its tournament: {how}.{where}{note}"


def conference_body(state, conf, rows, n_sims, finals, race_html) -> str:
    by = {t.idx: t for t in state.teams}
    body = ""
    for r in rows:
        t = by[r["idx"]]
        w, l, cw, cl = record(state, t.idx)
        p = r["p"]
        body += (f'<tr><td>{team_link(t, 2)}</td><td class="num">{rec(cw, cl)}</td>'
                 f'<td class="num dim">{rec(w, l)}</td>'
                 f'{odds_cell(p["win_reg_season"], zero=True)}{odds_cell(p["conf_top4"], zero=True)}'
                 f'{odds_cell(p["win_conf_tourney"], True, zero=True)}{odds_cell(p["make_field"])}</tr>')
    table = (f'<div class="tw"><table class="odds"><thead><tr><th>Team</th><th class="num">Conf</th>'
             f'<th class="num dim">All</th><th class="num">Regular season</th><th class="num">Top-4 seed</th>'
             f'<th class="num">Tournament</th><th class="num">NCAA field</th></tr></thead>'
             f'<tbody>{body}</tbody></table></div>')
    pairs = ""
    if finals:
        items = "".join(
            f'<li><span class="often"><b>{pct(f["p"])}</b></span>{team_link(by[f["a"]], 2)}'
            f'<span class="split"><i style="width:{100 * f["a_wins"]:.1f}%"></i></span>'
            f'{team_link(by[f["b"]], 2)}<span class="who">{e(by[f["a"]].school)} wins {pct(f["a_wins"], 0)}</span></li>'
            for f in finals[:6])
        pairs = f'<section class="block"><div class="bh"><h2>Likeliest tournament finals</h2></div><ol class="finals">{items}</ol></section>'
    others = " ".join(f'<a href="../{slug(c.name)}/">{e(c.name)}</a>'
                      for c in sorted(state.conferences, key=lambda c: c.name) if c.name != conf.name)
    league = [{"idx": r["idx"], "team": r["team"], "conference": conf.name, "p": r["p"]} for r in rows]
    return f"""<h1 class="ph">{e(conf.name)}</h1>
{updated_line(state, n_sims)}
{conf_card(state, conf, league, 2, big=True)}
<section class="block"><div class="bh"><h2>The race</h2></div>{table}</section>
{race_html}
{pairs}
<section class="block"><div class="bh"><h2>How the tournament works</h2></div>
<p>{e(format_text(conf))} Seeds go by conference record. Ties are broken by head-to-head
results, then by the record against the teams highest in the standings, then by rating.
The champion takes the conference's automatic bid; a champion still moving up to Division I
cannot, and the runner-up takes it instead.</p></section>
<p class="others">Other conferences: {others}</p>"""


def race_html(state, conf, magic) -> str:
    """Who can still win the regular season outright, and what each needs,
    from the results alone."""
    if not magic:
        return ""
    by = {t.idx: t for t in state.teams}
    rows = ""
    for m in magic:
        t = by[m["idx"]]
        if m["status"] == "clinched":
            say = '<b class="tag in">Clinched a share</b>'
        elif m["status"] == "out":
            say = '<span class="tag out">Out of the title race</span>'
        else:
            say = (f'Magic number <b>{m["magic"]}</b>: its wins and '
                   f'{e(by[m["chaser"]].school)}\'s losses that clinch a share'
                   if m["chaser"] is not None else "")
        rows += f'<li>{team_link(t, 2)}<span class="mn">{say}</span></li>'
    return (f'<section class="block"><div class="bh"><h2>The regular-season title</h2></div>'
            f'<ul class="magic">{rows}</ul></section>')


# Bracketology and the bubble

REGION_ORDER = [1, 16, 8, 9, 5, 12, 4, 13, 6, 11, 3, 14, 7, 10, 2, 15]


def seed_move(mv) -> str:
    """A team's move in the projected field since the day before."""
    if mv == "new":
        return '<span class="sdmv up" title="New to the field">new</span>'
    if not mv:
        return ""
    lines = f'{abs(mv)} seed line{"s" if abs(mv) > 1 else ""}'
    if mv > 0:
        return f'<span class="sdmv up" title="Up {lines}">&#9650;{mv}</span>'
    return f'<span class="sdmv dn" title="Down {lines}">&#9660;{-mv}</span>'


def top_seeds(state, proj, league, fixed: bool) -> str:
    """The four 1 seeds as tiles in their own colours."""
    by = {t.idx: t for t in state.teams}
    odds = {r["idx"]: r["p"] for r in league}
    names = proj.get("regions") or [f"Region {k + 1}" for k in range(4)]
    ones = sorted((en for en in proj["entries"] if en["line"] == 1), key=lambda en: en["overall"])
    tiles = ""
    for en in ones:
        t = by[en["idx"]]
        color, tone = band_tone(t.color)
        title = odds.get(en["idx"], {}).get("win_title")
        tiles += (f'<a class="one1 {tone}" style="--tc:{color}" href="../team/{slug(t.school)}/">'
                  f'<span class="o-top">{plate(t, 34)}<em>{"" if fixed else en["overall"]}</em></span>'
                  f'<b>{e(t.school)}</b><span class="o-sub">{e(names[en["region"]])}, '
                  f'{rec(*en["record"])}</span>'
                  f'<span class="o-sub">{pct(title)} to win it all</span></a>')
    return f'<div class="ones">{tiles}</div>'


def region_pods(state, proj, league, rg: int, fixed: bool, moves: dict) -> str:
    """One region as its eight first games, each a pod of two lines joined
    by a bracket, the top half facing the bottom half."""
    by = {t.idx: t for t in state.teams}
    odds = {r["idx"]: r["p"] for r in league}
    measure = "reach_r32" if fixed else "make_field"
    cell: dict[int, list] = {}
    for en in proj["entries"]:
        if en["region"] == rg:
            cell.setdefault(en["line"], []).append(en)

    def line(entry, cls="pt"):
        t = by[entry["idx"]]
        mv = moves.get(slug(t.school))
        return (f'<span class="{cls}" style="--tc:{band_tone(t.color)[0]}">'
                f'<a href="../team/{slug(t.school)}/">{logo(t, 20)}<span class="nm">{e(t.school)}</span></a>'
                f'{seed_move(mv)}<b title="{e(t.school)}: {"wins its first game" if fixed else "makes the field"} '
                f'in {pct(odds.get(entry["idx"], {}).get(measure))} of seasons">'
                f'{pct(odds.get(entry["idx"], {}).get(measure))}</b></span>')

    pods = ""
    for k in range(0, 16, 2):
        rows = ""
        for s in REGION_ORDER[k:k + 2]:
            teams = cell.get(s, [])
            if len(teams) > 1:
                rows += (f'<li class="pduo" title="Opening round"><span class="sd">{s}</span>'
                         f'<span class="duo">{"".join(line(x) for x in teams)}</span></li>')
            elif teams:
                rows += f'<li><span class="sd">{s}</span>{line(teams[0])}</li>'
        side = "pod" if k < 8 else "pod flip"
        pods += f'<ol class="{side}">{rows}</ol>'
    names = proj.get("regions") or [f"Region {k + 1}" for k in range(4)]
    one = next((by[en["idx"]] for en in cell.get(1, [])), None)
    head = (f'<div class="rgn-h">{plate(one, 22) if one else ""}<h3>{e(names[rg])}</h3></div>')
    return f'<section class="rgn">{head}<div class="pods">{pods}</div></section>'


def bids_by_conference(state, proj) -> str:
    """How many teams each league puts in the field, as a row of its logos."""
    by = {t.idx: t for t in state.teams}
    confs: dict[str, list] = {}
    for en in sorted(proj["entries"], key=lambda en: en["overall"]):
        confs.setdefault(by[en["idx"]].conference, []).append(by[en["idx"]])
    multi = sorted(((c, ts) for c, ts in confs.items() if len(ts) > 1), key=lambda x: (-len(x[1]), x[0]))
    single = sum(1 for ts in confs.values() if len(ts) == 1)
    rows = ""
    for c, ts in multi:
        logos = "".join(f'<a href="../team/{slug(t.school)}/" title="{e(t.school)}">{logo(t, 22)}</a>'
                        for t in ts)
        rows += (f'<li><a class="bidn" href="../conference/{slug(c)}/">{e(c)}</a>'
                 f'<span class="bidlogos">{logos}</span><b>{len(ts)}</b></li>')
    note = (f'<p class="note">And {single} more {"league" if single == 1 else "leagues"} '
            f'with one team each.</p>' if single else "")
    return f'<ol class="bidrow">{rows}</ol>{note}'


def bracketology_body(state, proj, league, n_sims, seeds=None) -> str:
    by = {t.idx: t for t in state.teams}
    odds = {r["idx"]: r["p"] for r in league}
    fixed = bool(proj.get("fixed"))
    seeds = seeds or {}
    moves = {} if fixed else seeds.get("moves") or {}
    pods = "".join(region_pods(state, proj, league, rg, fixed, moves) for rg in range(4))
    key = ("Numbers are each team's chance of winning its first game."
           if fixed else "Numbers are each team's chance of making the field.")
    key += " Two teams on one line meet in the opening round."
    if moves and seeds.get("since"):
        d = dt.date.fromisoformat(seeds["since"])
        key += f" Arrows are seed lines gained or lost since {d:%A}."
    bids = (f'<section class="block"><div class="bh"><h2>Bids by conference</h2></div>'
            f'{bids_by_conference(state, proj)}</section>')
    if fixed:
        return f"""<h1 class="ph">The bracket</h1>
{updated_line(state, n_sims)}
<p class="lead">The {state.year} NCAA tournament as the committee seeded it.
<a href="../predictions/">Every team's chance to reach each round</a>.</p>
{top_seeds(state, proj, league, fixed)}
<p class="note bkey">{key}</p>
<div class="brk">{pods}</div>
{bids}"""
    seed_rows = ""
    for en in sorted(proj["entries"], key=lambda x: x["overall"]):
        t = by[en["idx"]]
        p = odds.get(en["idx"], {})
        bid = "auto" if en["bid"] == "auto" else "at-large"
        seed_rows += (f'<tr><td class="num">{en["overall"]}</td><td class="num">{en["line"]}</td>'
                      f'<td>{team_link(t, 1)} {seed_move(moves.get(slug(t.school)))}</td>'
                      f'<td>{e(t.conference)}</td><td class="dim">{bid}</td>'
                      f'<td class="num">{rec(*en["record"])}</td>{odds_cell(p.get("make_field"))}'
                      f'{odds_cell(p.get("top4_seed"))}</tr>')
    return f"""<h1 class="ph">Bracketology</h1>
{updated_line(state, n_sims)}
<p class="lead">The field if the season ended today, picked and seeded by the committee model.</p>
{top_seeds(state, proj, league, fixed)}
<p class="note bkey">{key}</p>
<div class="brk">{pods}</div>
<section class="block"><div class="bh"><h2>The cut line</h2><a href="../bubble/">Bubble watch</a></div>
{bubble_strip(state, proj, league, depth=1, seeds=seeds)}</section>
{bids}
<section class="block"><div class="bh"><h2>The seed list</h2></div>
<div class="tw"><table class="odds"><thead><tr><th class="num">#</th><th class="num">Seed</th><th>Team</th>
<th>Conference</th><th>Bid</th><th class="num">Record</th><th class="num">Field</th><th class="num">Top-4 seed</th></tr></thead>
<tbody>{seed_rows}</tbody></table></div></section>"""


def bubble_map(state, league, lo: float = 0.2, hi: float = 0.95) -> str:
    """Every team in the race for a place, its logo at its chance of making
    the field, stacked where they crowd."""
    by = {t.idx: t for t in state.teams}
    rows = sorted((r for r in league if lo <= r["p"]["make_field"] <= hi and by[r["idx"]].eligible),
                  key=lambda r: r["p"]["make_field"])
    gap = 3.0                       # in percentage points of the axis, a logo's width
    tops: list[float] = []
    items = ""
    for r in rows:
        x = 100 * (r["p"]["make_field"] - lo) / (hi - lo)
        lane = next((k for k, last in enumerate(tops) if x - last >= gap), None)
        if lane is None:
            lane = len(tops)
            tops.append(x)
        else:
            tops[lane] = x
        t = by[r["idx"]]
        items += (f'<a class="bm" href="../team/{slug(t.school)}/" style="left:{x:.2f}%;bottom:{lane * 30}px" '
                  f'title="{e(t.school)} {pct(r["p"]["make_field"])}">{logo(t, 24)}'
                  f'<span class="sr">{e(t.school)} {pct(r["p"]["make_field"])}</span></a>')
    ticks = "".join(f'<span style="left:{100 * (v - lo) / (hi - lo):.2f}%">{int(100 * v)}%</span>'
                    for v in (0.2, 0.35, 0.5, 0.65, 0.8, 0.95))
    half = 100 * (0.5 - lo) / (hi - lo)
    return (f'<div class="bmap-wrap"><div class="bmap" style="height:{max(1, len(tops)) * 30 + 34}px">'
            f'<span class="bm-half" style="left:{half:.2f}%"></span>{items}'
            f'<div class="bm-axis">{ticks}</div></div></div>'
            f'<p class="note">Every team with a 20% to 95% chance of making the field, at its chance.</p>')


def bubble_body(state, proj, league, n_sims) -> str:
    by = {t.idx: t for t in state.teams}
    if proj.get("fixed"):
        return f"""<h1 class="ph">Bubble watch</h1>
{updated_line(state, n_sims)}
<p class="lead">The field is set. <a href="../bracketology/">See the bracket</a> or
<a href="../predictions/">every team's chance to reach each round</a>.</p>"""
    rows = sorted((r for r in league if 0.15 <= r["p"]["make_field"] <= 0.9
                   and by[r["idx"]].eligible),
                  key=lambda r: -r["p"]["make_field"])
    body = ""
    for r in rows:
        t = by[r["idx"]]
        w, l, cw, cl = record(state, t.idx)
        p = r["p"]
        atl = p["make_field"] - p["win_conf_tourney"]
        body += (f'<tr><td>{team_link(t, 1)}</td><td>{e(t.conference)}</td><td class="num">{rec(w, l)}</td>'
                 f'{odds_cell(p["make_field"], True)}{odds_cell(p["win_conf_tourney"])}'
                 f'{odds_cell(max(atl, 0.0))}</tr>')
    return f"""<h1 class="ph">Bubble watch</h1>
{updated_line(state, n_sims)}
<section class="block"><div class="bh"><h2>The race for a place</h2></div>{bubble_map(state, league)}</section>
<section class="block"><div class="bh"><h2>Either side of the cut line</h2></div>{bubble_strip(state, proj, league, depth=1)}</section>
<section class="block"><div class="bh"><h2>Everyone between 15% and 90%</h2></div>
<div class="tw"><table class="odds"><thead><tr><th>Team</th><th>Conference</th><th class="num">Record</th>
<th class="num">Field</th><th class="num">Auto bid</th><th class="num">At-large</th></tr></thead>
<tbody>{body}</tbody></table></div></section>"""


def this_week_body(state, stakes, n_sims) -> str:
    week = state.default_week()
    first = state.week_start(week)
    stakes = [s for s in stakes if s["game"]["week"] == week]
    return f"""<h1 class="ph">This week's games</h1>
{updated_line(state, n_sims)}
<p class="lead">The week of {first:%B} {first.day}, the games that move the NCAA field most first.</p>
{stakes_list(state, stakes, depth=1, by_day=True)}"""


ROUNDS = [("make_field", "Field"), ("reach_r32", "R32"), ("reach_s16", "Sweet 16"),
          ("reach_e8", "Elite 8"), ("reach_f4", "Final 4"), ("reach_final", "Final"),
          ("win_title", "Title")]


def heat(p, zero=False, tip: str = "") -> str:
    """A chance as a number on a cell shaded by it."""
    p = float(p or 0.0)
    tip = f' title="{e(tip)}"' if tip else ""
    return (f'<td class="num hc" style="--h:{min(1.0, p) * 100:.0f}%"{tip}>'
            f'{pct(p, 2, zero) if p > 0 else ""}</td>')


def title_race(state, league, n: int = 10) -> str:
    """Who wins it all, as one bar: each favourite's share in its colour,
    the rest of the field after them."""
    by = {t.idx: t for t in state.teams}
    rows = sorted(league, key=lambda r: -r["p"]["win_title"])[:n]
    rest = max(0.0, 1.0 - sum(r["p"]["win_title"] for r in rows))
    segs = "".join(f'<i style="flex:{r["p"]["win_title"]:.4f};--c:{e(by[r["idx"]].color or "#4e6a82")}" '
                   f'title="{e(r["team"])} {pct(r["p"]["win_title"])}"></i>' for r in rows)
    segs += f'<i class="rest" style="flex:{rest:.4f}" title="Everyone else {pct(rest)}"></i>'
    keys = "".join(f'<li>{team_link(by[r["idx"]], 1)}<b>{pct(r["p"]["win_title"])}</b></li>' for r in rows)
    keys += f'<li class="rest"><span>Everyone else</span><b>{pct(rest)}</b></li>'
    return (f'<section class="block"><div class="bh"><h2>Who wins it all</h2></div>'
            f'<div class="trace" role="img" aria-label="Chance of winning the title">{segs}</div>'
            f'<ol class="tkeys">{keys}</ol></section>')


def predictions_body(state, proj, league, n_sims) -> str:
    by = {t.idx: t for t in state.teams}
    fixed = bool(proj.get("fixed"))
    seed = {en["idx"]: en["line"] for en in proj.get("entries", [])}
    names = proj.get("regions") or []
    region = {en["idx"]: en["region"] for en in proj.get("entries", [])}
    rows = [r for r in league if (r["idx"] in seed) or r["p"]["make_field"] >= 0.01]
    if fixed:
        # Only the teams still in it, and only the rounds still to be won.
        out = {g["away_idx"] if g["status"] == 1 else g["home_idx"]
               for g in state.games if g["kind"] == "ncaa" and g["status"] != 0}
        rows = [r for r in rows if r["idx"] not in out]
    rows.sort(key=lambda r: (-r["p"]["win_title"], -r["p"]["reach_f4"], -r["p"]["make_field"]))
    cols = ROUNDS[1:] if fixed else ROUNDS
    while len(cols) > 1 and rows and all(r["p"][cols[0][0]] >= 0.99995 for r in rows):
        cols = cols[1:]
    head = "".join(f'<th class="num">{label}</th>' for _, label in cols)
    body = ""
    for r in rows:
        t = by[r["idx"]]
        s = seed.get(r["idx"])
        where = (f' <span class="dim">{e(names[region[r["idx"]]])}</span>'
                 if fixed and names and r["idx"] in region else "")
        body += (f'<tr><td class="num">{s or ""}</td><td>{team_link(t, 1)}{where}</td>'
                 + "".join(heat(r["p"][m], tip=f"{t.school}, {label}: {pct(r['p'][m])}")
                           for m, label in cols) + "</tr>")
    seed_note = ("" if fixed else "Seeds are the field if the season ended today.")
    lead = ("Every team left and its chance to reach each round." if fixed else
            "Every contender's chance to reach each round of the NCAA tournament.")
    upsets = ""
    if fixed:
        # The games still to play where the worse seed is likeliest to win.
        picks = []
        for g in state.games:
            if g["kind"] != "ncaa" or g["status"] != 0 or g["pwin_home"] != g["pwin_home"]:
                continue
            sh, sa = seed.get(g["home_idx"]), seed.get(g["away_idx"])
            if not sh or not sa or sh == sa:
                continue
            dog, fav, p = ((g["home_idx"], g["away_idx"], g["pwin_home"]) if sh > sa
                           else (g["away_idx"], g["home_idx"], 1 - g["pwin_home"]))
            if p >= 0.25:
                picks.append((p, dog, fav))
        picks.sort(reverse=True)
        if picks:
            items = "".join(
                f'<li><span class="sd">{seed[d]}</span>{team_link(by[d], 1)}'
                f'<span class="at">over</span><span class="sd">{seed[f]}</span>{team_link(by[f], 1)}'
                f'<b>{pct(p, 0)}</b></li>' for p, d, f in picks[:10])
            upsets = (f'<section class="block"><div class="bh"><h2>Upset picks</h2></div>'
                      f'<ol class="upsets">{items}</ol><p class="note">The games still to play '
                      f'where the worse seed wins most often.</p></section>')
    return f"""<h1 class="ph">NCAA tournament predictions</h1>
{updated_line(state, n_sims)}
<p class="lead">{lead} {seed_note}</p>
{title_race(state, league)}
{upsets}
<div class="tw"><table class="odds pred"><thead><tr><th class="num">Seed</th><th>Team</th>{head}</tr></thead>
<tbody>{body}</tbody></table></div>"""


def teams_body(state, league) -> str:
    by = {t.idx: t for t in state.teams}
    odds = {r["idx"]: r["p"]["make_field"] for r in league}
    out = ""
    for c in sorted(state.conferences, key=lambda c: c.name):
        items = "".join(
            f'<li>{team_link(by[i], 1)}<span class="tb"><i style="width:{100 * (odds.get(i) or 0):.1f}%"></i></span>'
            f'<b>{pct(odds.get(i))}</b></li>'
            for i in sorted(c.team_idxs, key=lambda i: (-(odds.get(i) or 0), by[i].school)))
        out += f'<section class="tc"><h2><a href="../conference/{slug(c.name)}/">{e(c.name)}</a></h2><ul>{items}</ul></section>'
    return f'<h1 class="ph">All 365 teams</h1><p class="lead">Each team\'s chance of making the NCAA tournament.</p><div class="teams">{out}</div>'


def conferences_body(state, league) -> str:
    return (f'<h1 class="ph">Conferences</h1><p class="lead">How many bids each league can expect, '
            f'and who takes its automatic one.</p>{conference_cards(state, league, depth=1)}')


def method_body(state, n_sims) -> str:
    p = state.params
    left = sum(1 for g in state.games if g["status"] == 0 and g["kind"] == "reg")
    steps = [("Every game left", f"{left:,} games", "played from each team's rating"),
             ("Conference tournaments", f"{len(state.conferences)} champions", "each in its own format"),
             ("Selection Sunday", f"{p.field_size} teams", "picked and seeded like the committee"),
             ("The bracket", "1 champion", "played to the title game")]
    flow = "".join(f'<li><b>{a}</b><em>{b}</em><span>{c}</span></li>' for a, b, c in steps)
    facts = [(f"{p.hca:.2f}", "points of home court"), (f"{p.sigma:.1f}", "points a result can swing"),
             ("105 of 108", "at-large teams picked as the committee did, 2024 to 2026"),
             ("0.83", "seed lines off the committee, on average")]
    strip = "".join(f'<li><b>{a}</b><span>{b}</span></li>' for a, b in facts)
    return f"""<h1 class="ph">How it works</h1>
<p class="lead">One season is played to a champion, {sims(n_sims)} times. A team's chance is how
often it got there.</p>
<ol class="flow">{flow}</ol>
<ul class="facts">{strip}</ul>
<div class="prose">
<h2>A game</h2>
<p>Each team's strength is ESPN's Basketball Power Index: points better than an average Division I
team on a neutral floor. The home team gets {p.hca:.2f} points, the average home margin in last
season's conference games. A result lands around that with a spread of {p.sigma:.1f} points, how
far last season's results landed from a rating fitted to the whole season. Each simulated season
also draws a team's true strength around its rating, once, since a team BPI misjudges is misjudged
all season; that error is {p.rating_sd_start:.1f} points before a game is played and narrows as a
team's results come in.</p>
<h2>The conference</h2>
<p>Each conference is ordered by conference record, with ties broken by head-to-head, then the
record against the teams highest in the standings, then rating. Its tournament is played in the
format it used last March, resized where its membership changed. The champion takes the
automatic bid.</p>
<h2>The committee</h2>
<p>A simulated season is judged on the two sheets the committee reads. One is a margin rating over
every game between Division I teams, with margins capped at {p.margin_cap:.0f} points, which is what the
NET is built from. The other is wins above bubble: each win and loss against what a team on the
bubble would have done in the same game. A team's place on the seed list is its rating plus
{p.wab_points:.2f} points for each win above bubble, plus the committee's own judgment, a spread of
{p.committee_sd:.1f} points. Picked that way from the real results, the model chose 105 of the 108
at-large teams the committee chose from 2024 to 2026, and put the field within 0.83 of a seed
line of its real seed on average.</p>
<h2>The field</h2>
<p>From 2027 the field is 76 teams: an automatic bid for each of the 32 conference champions and 44
at-large bids. The 12 lowest-seeded automatic qualifiers play each other in the opening round, and
so do the 12 lowest-seeded at-large teams. The 64 left are seeded down an S-curve into four regions
and the bracket is played on neutral floors.</p>
<h2>What a game is worth</h2>
<p>Every remaining game is played in every simulated season, so a team's chance at any measure can
be split by who won a given game. The difference between the two halves is that game's swing.
Only swings the simulation can tell from noise are shown as calls, with the false discovery rate
held at 5% across each week's games.</p>
<h2>Conference tournaments and March</h2>
<p>A tournament game is part of the guide as soon as both teams are known, so a bubble team can
see which conference tournament upsets to root against. Once the bracket is announced the
committee's part is done: the real field, seeds and regions are played from there, with every
result so far kept, and each game's worth is counted in title odds.</p>
<h2>The day before</h2>
<p>Each update also plays the last day's games again from the morning before them, so a finished
game has the same two numbers an upcoming one has. A team's page lists the results that moved its
odds and by how much, and the front page lists the results that moved the field most. Each
team's odds are kept day by day across the season, which is the line on its page.</p>
<h2>During the day</h2>
<p>The season is simulated again every hour from the latest results. In between, scores come
straight from ESPN, and a team's page moves its odds by each game that has finished since: the
result against the pregame chance, times what that game is worth to the team.</p>
</div>"""


def sim_body(state) -> str:
    return ("""<h1 class="ph">College basketball season simulator</h1>
<p class="lead">One simulated season, from today to the title game. Pick a team and this page
follows it.</p>
<div id="sim"><div class="skel"></div><div class="skel"></div><div class="skel"></div></div>""")


def privacy_body() -> str:
    google = ""
    if ga_tag():
        google = (" Google Analytics also measures visits. It sets cookies in your browser, "
                  "except for visitors in the European Union, the United Kingdom, Switzerland, "
                  "Iceland, Liechtenstein and Norway, where it runs without them. "
                  '<a href="https://policies.google.com/technologies/partner-sites" '
                  'rel="noopener">How Google uses that data</a> is Google\'s to say.')
    return f"""<h1 class="ph">Privacy</h1>
<div class="prose">
<p class="lead">{SITE_NAME} has no accounts and asks for nothing about you.</p>
<h2>What stays in your browser</h2>
<p>The team you picked and the measure you last chose are saved in your browser, so the site
opens where you left it. They are not sent anywhere.</p>
<h2>How visits are counted</h2>
<p>The site is served by Cloudflare, which sees each request as any host does. Cloudflare Web
Analytics counts page views without cookies.{google}</p>
<h2>Live scores</h2>
<p>While games are on, your browser asks ESPN for the scores directly, so ESPN receives that
request as it would a visit to its own site.</p>
<h2>Questions</h2>
<p>Write to <a href="mailto:{CONTACT}">{CONTACT}</a>.</p>
</div>"""


def not_found_body() -> str:
    return ('<h1 class="ph">No page here</h1><p class="lead">That address has no page. '
            '<a href="/">Pick a team on the front page</a> or '
            '<a href="/teams/">find it in the list of every team</a>.</p>')
