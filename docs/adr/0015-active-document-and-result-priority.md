# ADR 0015: Active document capture and result presentation priority

Date: 2026-12-19. Status: implemented; validation tracked in PROGRESS.md.

## Context

Returning to an older Firefox tab produced its correct window title but also the selected
text retained by a hidden lesson tab. AT-SPI exposes cached documents for multiple tabs under
one active browser window. Separately, a background focus request could leave a result behind
another app even though its native window existed and was visible.

## Decision

- C locates one showing/visible accessible document inside the active browser frame before
  reading text. Hidden tab documents and nested hidden documents are excluded. All selection
  priority and multi-paragraph handling are scoped to that one document.
- Document and frame titles must agree; title/focus/visibility are rechecked after extraction.
  Ambiguous or changing trees return no captured text and use the existing clarification.
  The browser connector still uses its active-tab API and is checked with retained selections
  in multiple tabs. No clipboard access, simulated copy shortcut or core contract is added.
- D creates new execution windows hidden, attaches their focus callback, then presents both
  new and restored windows through one show/unminimize/focus path. Temporary always-on-top
  priority makes the latest requested window visible over ordinary applications even when
  the desktop declines a background keyboard-focus request.
- Priority is released when the window receives focus. Opening another execution also
  releases older result windows' priority, avoiding a stack of pinned saved results.
  The three-window cap and processing overlay behavior remain unchanged.
- Native tests use a separate ordinary GTK application, inspect the precise native X11
  window's actual WM properties before automation can focus it, and test recreation as well
  as reuse. Explicit WM activation is confined to the isolated test's own process groups;
  the product uses Tauri's normal presentation API, without a remote-input portal.

## Limits

The accessibility fallback requires an identifiable, uniquely showing document. Split views,
unusual custom browser titlebars and accessibility-tree transitions may require explicit
context instead of guessing a source. Other desktop/OS focus policies still need validation;
priority presentation does not override a secure desktop or exclusive fullscreen policy.
