---
name: verify-site
description: Build a small static export, serve it, and check the pages at desktop and phone widths. Use after any change to web/ (pages.py, export.py, templates, app.js, season.js, app.css) to confirm it works in a browser rather than in theory.
---

# Verify the site

A change to the web layer is not done until a built page has been looked at. The
dev server is not enough: the static build rewrites paths, injects the head and
writes the data files, and most things that break, break there.

On Kai's Windows laptop write `.venv/Scripts/python.exe` for `python`.

## Build

```bash
python -m cbbroot.cli export --out site --sims 20000
```

Near a minute once the kernel is compiled. The numbers will be noisy and almost
nothing will clear the significance filter; that is expected and not what is
being checked.

For a pages-only change there is no need to simulate again. This writes every
page from the data already in `site/data`:

```bash
python -m cbbroot.cli render --out site --no-cards
```

and this takes the live site's numbers when there is no local build:

```bash
python -m cbbroot.cli republish --out site
```

`site/` is ignored by git.

## Check

```bash
pip install playwright && playwright install chromium
python .claude/skills/verify-site/check_pages.py site \
  C:/Program Files/Git/ /teams/ /this-week/ /bracketology/ /bubble/ /predictions/ /conference/big-ten/ /team/duke/ /season-simulator/ \
  --shots shots
```

It opens each address at 1280 and 390 wide and reports any page that scrolls
sideways, logs an error, asks for a missing file, or loses `.writeup`, the
written section crawlers read. If the browser cannot be downloaded, `--channel
chrome` or `--channel msedge` uses one already installed. If there is none, say
the pages were not looked at rather than calling the change checked.

Then look at the screenshots, and take them again with `--dark`. The script does
not know whether a page looks right. For March, build the 2026 tournament as of a day with `SeasonState.as_of` and check
the bracket, Predictions and a team page.

Tables may scroll inside their wrapper: `table.scrollWidth > wrap.clientWidth`
says one needs sideways dragging.

## With the desktop app's preview pane

On the laptop the pane is a quick look: `preview_start` the `cbbroot` config in
`.claude/launch.json`, and never background a server with Bash. Prefer
`javascript_tool` to screenshots there, since the pane often fails to paint. Stop
the server afterwards.

## Cached assets

The HTML tags `app.css` and `app.js` with the build time, so a rebuilt export
serves fresh ones. Hand-copying a file into an existing export does not: fetch
the versioned URL with `{cache: "reload"}` first, then reload.

## Afterwards

Delete `shots/`, and any export written outside `site/`.
