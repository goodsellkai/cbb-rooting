"""Rebuild the site from what is already published, without simulating.

A stylesheet, a template or a page's wording does not move a number, but a
full build spends minutes working them all out again. This fetches the live
site's data files and writes every page from them, which is the same last
step a full build takes, so the two cannot drift.

    cbbroot republish --out site
"""

from __future__ import annotations

import json
import shutil
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .export import render_site
from .payload import slug

WORKERS = 16
TIMEOUT = 60
TRIES = 3


def _get(url: str) -> bytes:
    """A published file. A read that times out is tried again: one slow
    response should not fail the whole republish."""
    for attempt in range(TRIES):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "cbbroot-republish"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return r.read()
        except OSError:
            if attempt == TRIES - 1:
                raise
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def republish(out: Path, source: str, log=print) -> None:
    t0 = time.perf_counter()
    base = source.rstrip("/")
    if out.exists():
        shutil.rmtree(out)
    (out / "data").mkdir(parents=True)
    names = ["state.json", "league.json", "projection.json", "stakes.json", "finals.json",
             "history.json", "movers.json", "lastnight.json"]
    for name in names:
        try:
            (out / "data" / name).write_bytes(_get(f"{base}/data/{name}"))
        except OSError:
            # A file a newer build added, missing from an older site.
            if name in ("history.json", "movers.json", "lastnight.json"):
                continue
            raise
    state = json.loads((out / "data" / "state.json").read_text(encoding="utf-8"))
    jobs = [f"team/{slug(t['name'])}.json" for t in state["teams"]]
    n = 0
    while True:
        try:
            _get(f"{base}/data/season/{n}.json")
        except OSError:
            break
        n += 1
        if n > 500:
            break
    jobs += [f"season/{i}.json" for i in range(n)]

    def one(rel):
        path = out / "data" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_get(f"{base}/data/{rel}"))

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(one, jobs))
    log(f"fetched {len(jobs) + len(names)} files from {base}")
    render_site(out, log=log)
    log(f"{out}: rebuilt in {time.perf_counter() - t0:.0f}s, numbers unchanged from {base}")
