"""cbbroot on the command line.

    cbbroot export --out site --sims 200000   the whole static site
    cbbroot serve --sims 20000                 a small build, served locally
    cbbroot guide --team Duke                  one team's odds in the terminal
    cbbroot refresh                            re-pull the season into the cache
    cbbroot republish --out site               the pages again, numbers as published
    cbbroot render --out site                  the pages again from a local build
"""

from __future__ import annotations

import argparse
import functools
import http.server
import sys
import tempfile
from pathlib import Path


def cmd_export(args) -> None:
    from .web.export import export
    export(Path(args.out), n_sims=args.sims)


def cmd_republish(args) -> None:
    import os
    from .web.republish import republish
    republish(Path(args.out), args.source or os.environ.get("CBBROOT_SITE_URL") or "https://cbb.cfbroot.com")


def cmd_render(args) -> None:
    from .web.export import render_site
    render_site(Path(args.out), with_cards=not args.no_cards)


def cmd_serve(args) -> None:
    from .web.export import export
    out = Path(args.out) if args.out else Path(tempfile.mkdtemp(prefix="cbbroot-"))
    if not args.no_build:
        export(out, n_sims=args.sims)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(out))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    print(f"serving {out} on http://127.0.0.1:{args.port}", flush=True)
    server.serve_forever()


def cmd_guide(args) -> None:
    from .config import METRIC_LABELS, SimConfig
    from .data.loader import load_season
    from .sim.engine import run_league
    from .sim.leverage import headline, swings
    state = load_season()
    team = state.team_by_name(args.team)
    if team is None:
        sys.exit(f"no team called {args.team!r}")
    lg = run_league(state, SimConfig(n_sims=args.sims))
    j = lg.slot(team.idx)
    h = headline(lg, j)
    print(f"{team.school} ({team.conference}), {lg.n_sims:,} seasons")
    for m, v in h.items():
        print(f"  {METRIC_LABELS[m]:42s} {100 * v['p']:6.2f}%")
    sw = swings(lg, j)
    k = sw["metrics"].index("make_field")
    rows = sorted(range(len(lg.window_games)), key=lambda i: -abs(sw["delta"][i, k] or 0))
    print("Games that move its field odds most:")
    for i in rows[:12]:
        g = lg.window_games[i]
        d = sw["delta"][i, k]
        side = g["home"] if d >= 0 else g["away"]
        print(f"  {g['day']}  {g['away']} at {g['home']}: root for {side} "
              f"({100 * abs(d):.2f} points{'' if sw['sig'][i, k] else ', noise'})")


def cmd_refresh(args) -> None:
    from .data.loader import load_season
    state = load_season(force=True)
    print(f"{state.year}: {len(state.games)} games, {len(state.d1_teams)} teams")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="cbbroot")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("export", help="write the static site")
    p.add_argument("--out", default="site")
    p.add_argument("--sims", type=int, default=200_000)
    p.set_defaults(fn=cmd_export)
    p = sub.add_parser("republish", help="write the pages again from the live site's numbers")
    p.add_argument("--out", default="site")
    p.add_argument("--source", default="")
    p.set_defaults(fn=cmd_republish)
    p = sub.add_parser("render", help="write the pages again from a local build's numbers")
    p.add_argument("--out", default="site")
    p.add_argument("--no-cards", action="store_true")
    p.set_defaults(fn=cmd_render)
    p = sub.add_parser("serve", help="build a small site and serve it")
    p.add_argument("--out", default="")
    p.add_argument("--sims", type=int, default=20_000)
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-build", action="store_true", help="serve --out as it is")
    p.set_defaults(fn=cmd_serve)
    p = sub.add_parser("guide", help="one team's odds in the terminal")
    p.add_argument("--team", required=True)
    p.add_argument("--sims", type=int, default=20_000)
    p.set_defaults(fn=cmd_guide)
    p = sub.add_parser("refresh", help="re-pull the season into the cache")
    p.set_defaults(fn=cmd_refresh)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
