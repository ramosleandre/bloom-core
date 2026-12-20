# Interface refinement (2026-12-19)

Status: implemented and verified within the limits below. No commit or push performed.

## Scope and preserved behavior

Implemented the accepted [design proposal](../interface-design-proposal.md) within D's React
components and a separate workspace.css. Retained the original font family, logo, icons,
dark palette and sage/lilac values. Original styles.css and PieMenu.tsx remain byte-identical
to the pre-refinement working-tree versions. App's capture, IPC, shortcut, pie surface and
execution controller code also remains byte-identical, excluding imports and the redesigned
main-page rendering. No new dependency, core contract, model task or native implementation
change was introduced. Preservation hashes are recorded with the raw results.

## What changed

- Activity is immediately visible with date groups, source-aware search and readable action,
  source, time and outcome. Clicking a live entry opens its saved execution directly; a
  separate details control retains risk, approval, timings and technical JSON.
- A compact manual-context disclosure stays above history even with 100 entries. All eight
  actions, text/file input and the existing context rules remain available. When blank input
  would reuse a previous capture, the interface identifies that behavior and available title.
  Promotional hero, decorative orbits, permanent process explanation and slogan footer were
  replaced by functional headings and optional help.
- Standalone results use one action heading, expandable source and readable body. Editing,
  copying, local saving, result metadata and follow-up actions remain. The browser/native
  failure fallback and previous-result selector remain available below history.
- Clarification options retain one-click answers, with a compact custom input for choices
  and multiline input for open questions. Request correlation and duplicate-submit guards
  remain intact. Approval has one editable preview; readonly calendar content, reasons,
  expiry, edit/approve/reject and explicit cancellation remain available.
- Preferences keep the existing controls and persistence with shorter copy, compact spacing
  and larger useful metadata. New styles are scoped away from the floating pie.

## Verification

| Check | Actual result |
|---|---|
| make check | PASS: 83 Python tests, format/lint/types and four architecture contracts |
| npm --prefix shell run check | PASS: generated contracts, Prettier and TypeScript |
| npm --prefix shell run build | PASS: final production bundle |
| npm --prefix shell run test:capture | PASS: active-document/selection/identity fixture assertions |
| Default browser suite | 18 PASS, including five new interface cases; three opt-in live/model cases skipped |
| Two opt-in live cases | 2 PASS separately: actual edited note file and dedicated-window/context/question recovery |
| Native WebKit GNOME path | PASS: actual save, safe formatting, close/reopen, pending question, cancellation, three-view bound, status, menu restoration and foreground completion/recreation |
| Native WebKit forced-X11 path | PASS: same lifecycle plus verified desktop-root cursor movement |
| Final pie comparison | Six final PNG renders byte-identical to originals: sage/lilac × 1/3/5 actions at 480 × 480 |
| Manual visual review | Main 1320 × 900 and 760 × 620; execution 560 × 680 and 400 × 420; result, question, approval and preferences |
| git diff --check | PASS |

New interaction tests cover a 100-entry history, source search, direct result opening and
separate diagnostics; safe edit/copy/save at minimum execution size; short/long clarification
with request identity and duplicate prevention; one approval editor, edited submission,
readonly calendar rejection and expiry; complete quiz choices and locked correction.
Existing tests retain keyboard navigation, independent pie surfaces, shortcut anchoring,
processing/cancellation/late-response protection, retry and disconnect checks.

Browser visual-review screenshots use synthetic state. The final main screen uses a stub
native bridge to display the desktop layout; it is not a screenshot of a real Tauri main
window. The saved native result screenshot comes from the actual WebKit/X11 lifecycle test.
GNOME ignores the test's synthetic pointer warps, so physical GNOME movement is still a
manual check. X11 movement passed independently. No new universal DPI/platform claim is made.

Raw logs, before/final screenshots, preservation hashes, pie comparisons and resource reports:
`lab/results/2026-12-19_ui-refinement/`.

## Resources and corrected test invocations

No real model weights were loaded. Generation checks use controlled local HTTP responses;
notes use actual approved temporary files. Browser/native checks ran sequentially with one
worker in fresh systemd scopes capped at 1,100 MiB RAM and 128 MiB swap. No native compilation
was needed for this React/CSS change: native checks used the existing executable with the
current Vite frontend. No available-RAM admission threshold was introduced.

| Run | Recorded scope peak | OOM / kills |
|---|---|---|
| Final combined default + two live browser runs | 1,153,433,600 bytes (the 1,100 MiB cap was reached; 15 max events) | 0 / 0 |
| Native GNOME lifecycle | 669,167,616 bytes | 0 / 0 |
| Native forced-X11 lifecycle | 693,637,120 bytes | 0 / 0 |

The combined browser scope completed successfully with about 1.6 MiB swap at the final sample.
A bounded check reaching its limit is not evidence of unlimited memory headroom. These finite
runs do not prove the absence of long-duration leaks; production soak testing remains open.

The first custom browser invocation ran from the repository root; its extension fixture
expects the shell directory and timed out waiting for its worker. The standard
npm --prefix shell test resolved it without changing capture code. The first native wait
also relied on uppercase presentation text through innerText; it now waits for actual
Core connected status. Both native paths subsequently passed. Initial failed-run resource
records are separately labelled. The restricted runner's subprocess permission issue was
resolved for the frontend checks, without changing project code.

## Remaining limits

Model relevance was not changed or re-evaluated. Actual-model UI inference was intentionally
not rerun for this presentation change. Physical GNOME mouse following, mixed-DPI/multiple
monitors, longer resource soak tests and other operating systems retain their earlier
validation limits. No known blocking interface failure remains from the checks above.
