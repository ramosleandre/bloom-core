# Active-tab context and foreground results

Date: 2026-12-19. Decision: [ADR 0015](../adr/0015-active-document-and-result-priority.md).

## Reproduced context regression

A real isolated Firefox session reproduced the report without loading any model. Open a
game article fixture, then a lesson in a newer tab, retain a selection in the lesson and
return to the older game tab. The original AT-SPI script returned:

```text
title: Deadlock article fixture — Mozilla Firefox
text: Deadlock fixture: two teams contest an arena.
      Korean vocabulary fixture: words are grouped by category.
source: selection
```

The script walked the entire active browser frame, including cached inactive documents.
Its global selection list allowed a hidden tab to override or contaminate current content.

The corrected capture first identifies one showing/visible document. Selection priority,
paragraph collection and nested-document handling are scoped to that document. Document
and frame titles must match, allowing normal browser brand suffixes; shared title prefixes
are insufficient. Identity, visibility and window focus are checked again after extraction.
Ambiguous/unnamed/changing trees request explicit context through the existing fallback.
Core contracts and the clipboard are unchanged.

Validation passed:

- Eleven pure capture-tree cases, also run in CI: both hidden-tab traversal orders, retained
  selections versus current whole-document input, hidden nested frames, ambiguous documents,
  stale/unusable titles, shared title prefixes, mid-capture tab switches, multi-paragraph
  object placeholders and an expired traversal deadline.
- Actual Firefox AT-SPI: document, paragraph and multi-paragraph selection, then the newer
  lesson/older game scenario with and without a current selection. The game title/text
  agree and the hidden lesson contributes no text.
- Actual headless Firefox extension/native host: the same multi-tab checks pass.
- Actual Chromium extension/native host: retained selection in a newer lesson, return to
  the older article, then clear its selection and capture its whole document; text, title
  and URL agree. The extension code did not require a change.
- An offline-built Python wheel contains the exact current capture.js, capture-document.mjs
  and browser_host.py assets. This is not standalone desktop packaging.

## Foreground regression checks

New and restored execution windows use one presentation function: temporary above-window
priority, show, unminimize and request focus. Actual focus releases the temporary priority;
presenting another execution releases older windows' priority. New windows are constructed
hidden so the focus listener is installed before presentation.

The real Tauri/WebKit test holds local HTTP generation while a separate ordinary GTK/X11
application is focused. Before WebDriver can select the result view, it verifies that the
exact result window is visible and actually active or above normal windows according to
the window manager. Explicit activation then removes its above state. Destroying/recreating
the saved result under the competing app also passes. Existing approval/file, question,
cancellation, Activity recovery, three-view cap, status and menu-restoration checks pass.

Native IDs are matched by the isolated process group and newly created window ID, avoiding
confusion between result windows that share a title. Test-only EWMH activation is restricted
to those owned windows. The product uses ordinary Tauri presentation and introduces no
remote-input portal or additional desktop permission.

Both default GNOME and forced X11 paths passed. Their raw reports are in
[the dated resource folder](../../lab/results/2026-12-19_active-context-foreground/README.md).
Peaks were 615,735,296 and 629,456,896 bytes respectively, below the 1,100 MiB test ceiling,
with zero recorded OOM events. Tests used a controlled HTTP response, not model weights.
Native builds used one Cargo job in a separate 1,800 MiB scope. Firefox checks ran separately
under a 1,000 MiB ceiling. These are bounded test-scope observations, not a leak-freedom claim.

Final checks: make check passed 81 Python tests and four import contracts; the default
browser suite passed 13 tests with three opt-in live/model cases skipped; capture unit
checks passed 11 cases; native unit checks passed four cases with one opt-in D-Bus case
ignored. Frontend contracts/format/types and build passed. Exact commands and resumption
notes: [PROGRESS.md](../../PROGRESS.md).

## Remaining limits

Original user pages were not copied into the repository; fixtures reproduce their tab
sequence. Untitled documents, unusual custom titlebars and split views may need explicit
context. Real mouse following on GNOME, mixed-DPI setups and other OS focus policies still
need manual/device validation. Existing saved executions are preserved; a new execution
is required to evaluate the corrected capture.
