---
name: verify-site
description: Build a small static export, serve it, and check the pages at desktop and phone widths. Use after any change to web/ (pages.py, export.py, templates, app.js, season.js, app.css) to confirm it works in a browser rather than in theory.
---

# Verify the site

A change to the web layer is not done until a built page has been looked at.
The static build rewrites paths, injects the head and writes the data files,
and most things that break, break there.

## Build and serve

`cbbroot serve` builds a small export into `--out` and serves it. The
`cbbroot` config in `.claude/launch.json` does that with 20,000 seasons, near
a minute once the kernel is compiled:

```
preview_start {name: "cbbroot"}
```

Never background a server with Bash. The numbers will be noisy and almost
nothing will clear the significance filter; that is expected and not what is
being checked.

For a pages-only change there is no need to simulate again:

```bash
.venv/Scripts/python.exe -m cbbroot.cli render --out site --no-cards
```

writes every page from the data already in `site/data`.

## Look

Check with `javascript_tool` rather than screenshots where possible, since the
pane often fails to paint:

- `document.documentElement.scrollWidth` equals `clientWidth`. Any excess is a
  horizontal scroll, which is the most common regression.
- The same at `resize_window` mobile (375) and 1280 wide, and in dark mode.
- Tables: `table.scrollWidth > wrap.clientWidth` says it needs sideways dragging.
- `.writeup` is present and visible after the app loads. It is what crawlers read.
- A team page, a conference page, Bracketology, Predictions, the bubble and
  the season simulator. For March, build the 2026 tournament as of a day with
  `SeasonState.as_of` and check the bracket, Predictions and a team page.
- The console, via `read_console_messages`.

## Afterwards

Stop the preview server. `site/` is ignored by git, so it can stay.

## Cached assets

The HTML tags `app.css` and `app.js` with the build time, so a rebuilt export
serves fresh ones. Hand-copying a file into an existing export does not: fetch
the versioned URL with `{cache: "reload"}` first, then reload.
