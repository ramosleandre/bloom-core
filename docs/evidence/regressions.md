# Regressions caught (O2)

> At least 3 regressions caught by tests, documented before end of March; at least one case where CI blocked a broken PR before `main`.
> The guide: *"A test that has never caught anything proves nothing; a test that stopped a broken release proves everything."*

## Regressions caught by a test

| Date | What broke | Test that caught it | PR | Fix |
|---|---|---|---|---|
| 2026-12-21 | Sense browser extension: the page text was never read in Firefox (its content scripts run in a sandbox, so the top-frame check `globalThis.top === globalThis` was always false) | `sense/tests/browser-test.py`, "page text of an article" (Firefox only; Chrome passed) | branch `surface/ext-browser`, not yet a PR | compare `window.top` with `window.self` |

## PRs blocked by CI

| Date | PR | CI step | What was broken |
|---|---|---|---|
