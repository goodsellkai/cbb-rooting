---
name: publish
description: Commit, push and trigger a site build for cbbroot. Use when Kai asks to publish, ship, deploy, push the site, or build and release the changes.
---

# Publish

Only run this when Kai has asked for it. Finishing a change is not a request to
publish it; say what is ready and wait.

Run the tests first. `pytest -q` takes about twenty seconds and the published
numbers depend on it.

## Commit

Author is Kai, and there is no Claude co-author trailer:

```bash
git -c user.name="Kai Goodsell" -c user.email="goodsellkai@gmail.com" \
  commit -q -m "<subject>" -m "<body>"
```

Subject in plain words, lower case after the first letter, no "feat:" prefixes.
Body says what was wrong and what now happens instead. No em dashes.

## Push

The credential helper has to be named explicitly on this machine:

```bash
git -c credential.helper= \
    -c 'credential.helper=!"/c/Program Files/GitHub CLI/gh.exe" auth git-credential' push
```

If it is rejected, fetch and rebase onto `origin/main` rather than merging.

## Build

Pushing does not publish. The `Publish site` workflow runs at 17 minutes past
every hour, or by hand:

```bash
"/c/Program Files/GitHub CLI/gh.exe" workflow run "Publish site" --ref main
```

Confirm it got a runner, then stop watching. A run that sits queued for fifteen
minutes and is cancelled with no logs means GitHub never assigned one; that is
not a code problem and nothing in the repo can prevent it.

A change to templates, CSS or page scripts alone does not need a simulation.
`Republish site` writes the pages again from the live site's numbers:

```bash
"/c/Program Files/GitHub CLI/gh.exe" workflow run "Republish site" --ref main
```

## Report

Give the run URL, the commit, and what will be different once it lands.
