# ADR 0014: Discreet processing overlay

Date: 2026-12-19. Status: implemented; verification tracked in PROGRESS.md.

## Context

Opening a full execution window during generation interrupted the desktop workflow.
The user requests a small cursor-following indicator, with windows appearing when there
is a question, approval, result or recoverable error. Memory is constrained on the target
desktop; this increment changes flow, not model training or the overall graphical direction.

## Decision

- Reuse the existing transparent pie webview for progress. Native progress mode is 280 by
  64 logical pixels, ignores pointer events, cannot take focus and follows with an offset.
  The native menu mode restores interactivity/focusability and its original dimensions.
  On Linux, realize the hidden GTK surface before updating its input shape, and give its
  WebKit widget a minimal size request so the 200-pixel default does not constrain progress.
- One sequential cursor query runs at most every 66 ms, only while the progress component
  is mounted. It is stopped on completion, cancellation, question, approval or disconnect.
  Positions use desktop coordinates, destination-monitor scaling and work-area bounds;
  the indicator flips away from the pointer near monitor edges. Unsupported global pointer
  lookup uses a centered fallback. No extra portal or cursor-control permission is introduced.
- Delay progress display by 180 ms to avoid flashing during brief operations. Main-view
  native transitions run through an ordered queue that skips obsolete work. A native mutex
  serializes layout changes/moves. Commands dispatch asynchronously so the GUI thread never
  waits on a worker holding the layout lock; event callbacks read an atomic mode flag.
- Capture/preparation keep execution windows hidden. A question opens once per request;
  its answer returns to progress. A prepared draft approval opens for review before any
  write. A completed/failed result opens once per execution. Cancelled menu selection does
  not raise an unsolicited result window.
- An explicit shortcut during processing opens compact cancellation controls. Activity
  continues to restore prior results. Escape closes that control; cancellation is explicit.
- Failure retry uses the frozen observation text or original file/start request, rather
  than recapturing Bloom's own window. Store the request in D's execution snapshot; omit
  duplicate text if the observation already preserves it. Existing snapshots remain readable.
- Connection loss hides the indicator and surfaces a reconnect notice for interrupted work.
  Restarting a crashed daemon still requires the existing launcher; no workflow engine or
  automatic replay is added. No RAM-admission threshold is restored.

## Validation and limits

Controlled local HTTP generation lets tests hold, complete, fail or cancel the real pipeline
without loading weights. Browser tests check delayed results, questions, approval before
write, retry, late-response cancellation and disconnect. The opt-in real Tauri/WebKit check
also checks native focus/geometry, menu restoration and X11 pointer movement with restoration
afterward. GNOME ignores XWayland's simulated physical pointer warps on this host; its default
check reports that movement limit explicitly. BLOOM_NATIVE_X11=1 exercises the desktop-root
path independently. Physical pointer movement under GNOME still needs a manual user check.
Cursor geometry has native unit cases for negative/scaled/small monitor bounds. Physical
mixed-DPI and other-OS desktop validation remain outstanding.
