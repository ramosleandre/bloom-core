# Discreet execution flow

Date: 2026-12-19. Decision: [ADR 0014](../adr/0014-discreet-processing-overlay.md).

The user requested progress near the pointer, followed by a result window only when ready.
This increment changes D's presentation and retry snapshots; it does not retrain the model
or change the core contracts, prompts or source-grounded reading formats.

## Implemented behavior

- Capture/preparation hide the selection/question window immediately. After 180 ms the
  existing pie webview shows a small, click-through, non-focusing status. Brief operations
  do not flash it. The cursor loop awaits each native call before scheduling another.
- Questions, approval and completed/failed results open once per request/run. A question's
  answer returns to progress. Ctrl+Space during generation opens compact cancellation
  controls. Escape releases the window; explicit Cancel stops the action.
- Cancellation stops polling and late model responses cannot reopen a cancelled result.
  Activity restores saved results. Retry uses the frozen observation or original file request.
  The saved request survives restart without duplicating captured text.
- Connection loss hides progress and surfaces a reconnect notice. No available-RAM admission
  threshold was restored, and no extra webview/thread is created for the progress indicator.

## Native checks and defects caught

The opt-in real Tauri/WebKit check uses an isolated live Python bridge and a controlled local
HTTP model response. It checks approval and actual file contents, safe formatted results,
native close/reopen, saved context, pending-question recovery, explicit cancellation, three
execution views at most, hidden question windows during generation, a visible 280-by-64
status without focus, shortcut controls, result reveal and restoration to a focused
480-by-480 interactive menu. The native handle set does not grow during progress.

It caught two Linux initialization defects that browser mocks cannot detect:

- Input-shape changes on a never-shown GTK surface aborted in Tao because no GdkWindow
  existed. Realize the hidden overlay before its first input-shape update, without mapping it.
- WebKitGTK's default height request kept the window at 200 pixels. An isolated GTK probe
  verified that a minimal widget size request permits the intended 64-pixel status height.

Overlay commands also dispatch asynchronously so a serialized layout change cannot block
the GUI thread while another caller holds its lock. Event callbacks only read the mode flag.
Tests await state propagation across the independent WebKit views instead of assuming the
result view and the main controller receive a completion snapshot simultaneously.

Both default GNOME and forced X11 desktop-root checks passed. X11 verifies actual changing
native overlay coordinates after two root-pointer updates and restores the test pointer.
On this GNOME session, XWarpPointer changes XWayland's cache but not the compositor's actual
pointer: GetPointer remained (1739, 788), and the overlay stayed correctly at (1437, 810),
flipped left near the screen edge. That run explicitly skips simulated physical movement.
Real mouse movement on GNOME and physical mixed-DPI/multi-monitor behavior still need user
validation. No remote-input portal or permission was introduced to automate that check.

## Resource evidence and limits

The [raw native scope reports](../../lab/results/2026-12-19_processing-flow/README.md)
record peaks of 604,618,752 bytes on the default desktop path and 645,451,776 bytes on X11,
below the 1,100 MiB test ceiling. Both report zero OOM events. The scope includes the Python
bridge, fake model endpoint, Vite, WebKit driver and native windows; it is not steady-state
product RAM. Native compilation used one job in a separate 1,800 MiB scope. No real model
weights were loaded for this increment, and no inference overlapped native compilation.

Browser integration tests use the real live bridge with controlled HTTP responses for
delayed completion, question/processing/result transitions, explicit cancellation including
a late response, original missing-file retry with approval before writing, model failure
followed by frozen-context retry, and abrupt backend disconnect. Python tests verify
persistence and compatibility of execution snapshots.

Final validation: make check passed all 81 Python tests and the four import contracts;
frontend contracts/format/types and production build passed; the default browser suite
passed 13 tests with three opt-in checks skipped, and the two live file/window-recovery
checks passed separately. Native tests passed four cases, with the private-D-Bus test
left opt-in. No actual-model evaluation was rerun for this flow-only change. Commands and
resumption notes are recorded centrally in [PROGRESS.md](../../PROGRESS.md).

These finite checks verify the flow and resource cleanup on the exercised paths. They do not
establish long-duration leak freedom, improved model relevance or other-platform compatibility.
