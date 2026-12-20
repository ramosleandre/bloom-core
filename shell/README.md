# Bloom shell · Block D

React/TypeScript and Tauri provide the main Activity window, native pie overlay, cursor
status and per-execution question/approval/result windows. The authenticated Python bridge
connects these to either the mock demo or live local assistants. See
[Getting started](../docs/getting-started.md) for the full teammate setup.

Commands below run from the repository root unless a different directory is stated.
Source paths in the component table are relative to this shell/ directory.

## Native prerequisites and launch

Install uv, Node.js 20.19+, npm, Rust/Cargo 1.86+ and native development libraries. Fedora:

```bash
sudo dnf install gcc-c++ make pkgconf-pkg-config gtk3-devel webkit2gtk4.1-devel openssl-devel librsvg2-devel dbus-devel gjs poppler-utils
make ui-setup
make ui
```

Other Linux distributions: [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/).
The launcher checks GTK3/WebKitGTK4.1 through pkg-config. A missing-library error concerns
system packages; make ui-setup only installs Python/npm dependencies. poppler-utils is for
textual PDF import in live mode.

| Workflow               | Demo            | Live                 |
| ---------------------- | --------------- | -------------------- |
| Desktop, full X11      | make ui         | make ui-live         |
| Desktop, GNOME Wayland | make ui-gnome   | make ui-live-gnome   |
| Browser preview        | make ui-preview | make ui-live-preview |

make desktop is equivalent to make ui. All live prerequisites, including local model and
browser capture, are in [the live guide](../docs/local-assistants.md). Live mode is explicit;
without it, context and execution are simulated. No email is sent in either mode.

On GNOME Wayland, run make gnome-setup once, follow any logout/login instructions and check
make gnome-status before launch. The adapter targets GNOME Shell 46. The dedicated launch
targets check its service and set GDK_BACKEND=x11 automatically. A manually forced XWayland
backend alone does not guarantee desktop-wide coordinates over native Wayland apps. Full
instructions: [GNOME adapter](gnome/README.md).

Linux is the validated desktop path. macOS implementation exists but has not been validated
on a reference Mac. Windows/WSL, other Wayland compositors, mixed-DPI displays and standalone
packaging need further validation. Native development libraries are required even under WSL.

## Interaction

Ctrl+Space opens the pie around the pointer on supported Linux paths; the macOS binding is
Command+Shift+Space. Escape, centre/background clicks, focus loss or the shortcut again
cancel the pie. Arrows navigate, Enter confirms and number keys select available actions.
The number, labels and order come from ActionPlan.candidates, not frontend ranking. The
pie preview never executes an action.

Live capture/preparation shows a small non-focusing, click-through cursor status. Questions,
approval and results use dedicated windows. During preparation, Ctrl+Space opens cancellation
controls; while waiting for a human answer, it restores that window. Escape/closing an
execution window does not cancel or approve: use the explicit controls. Closing the main
window exits Bloom; minimize through its native titlebar to keep it available.

Activity holds the latest 100 valid runs. Click a live row to reopen its saved result/source;
use the adjacent information control for risk, approval, timings and raw state. Demo rows
expand their simulated details. Search includes saved source titles where available.
Manual text/file input and all eight actions are in Use specific text or a local document.
With no new input, explicit actions can reuse the previous capture; the UI identifies it.
A result's Another action on this context deliberately reuses that frozen source.

Accent, motion, quick-launch and first-slot orientation preferences are saved locally.
Three execution windows may remain open; opening another releases an older saved view while
protecting the active question. Results remain in history. Foreground presentation is
requested temporarily for new/restored results. Details and limitations:
[live behavior](../docs/local-assistants.md).

## Development

make ui / make ui-live launches Python, Tauri and Vite hot reload together. From shell/,
npm run desktop launches the demo desktop workflow. npm run dev starts only Vite, not Python
or a native app. Ctrl+C stops the development processes.

For browser-only hot reload, first run make ui-build, then use separate terminals:

```bash
# Terminal 1, repository root; add --live for real local actions
uv run python -m bloom --ui --no-open
```

```bash
# Terminal 2, repository root
npm --prefix shell run dev
```

Change the port in terminal 1's launch link from 8765 to 1420, preserving #token=... .
The browser authenticates to the same backend. A bare URL does not authenticate a new tab.
Browser mode supports --port; the normal desktop development backend uses 8765.

## Component boundaries

| File                                                 | Responsibility                                                 |
| ---------------------------------------------------- | -------------------------------------------------------------- |
| src/App.tsx                                          | Composition, navigation, preferences and native coordination   |
| src/PieMenu.tsx                                      | Radial geometry and accessible selection                       |
| src/ActivityView.tsx                                 | History, source search, direct reopening and diagnostics       |
| src/LiveWorkspace.tsx                                | Manual context/actions and browser fallback results            |
| src/ExecutionView.tsx                                | Per-execution questions, approval, result, retry and follow-up |
| src/ResultPanel.tsx and src/FormattedText.tsx        | Quiz/edit/copy/save and inert Markdown rendering               |
| src/ApprovalPanel.tsx                                | Review/editor, reasons, expiry and approval response           |
| src/ProcessingStatus.tsx and src/useExecutionFlow.ts | Progress and ordered native window transitions                 |
| src/bridge.ts and src/native.ts                      | Typed transport and native shortcut lifecycle                  |
| src/styles.css and src/workspace.css                 | Original styles and scoped main/execution refinement           |
| src-tauri/src/overlay.rs                             | Native pie/status geometry and shortcut coordination           |
| src-tauri/src/executions.rs                          | Execution-window lifecycle and foreground presentation         |
| ../src/bloom/interface/bridge.py                     | D's authenticated transport and Interface implementation       |

Keep main/execution styling scoped away from the floating pie. The current refinement
preserves the original pie component/styles. Ranking weights are not calibrated confidence.

## IPC

The default server binds to 127.0.0.1:8765 and validates Host/Origin. Launch tokens travel in
URL fragments and the first WebSocket frame, not HTTP query strings or audit entries.
No commands or history are accessible before authentication. Generated types describe the
full message shapes; optional start fields default when omitted.

1. Connect to /api/ws; authenticate within five seconds with type=authenticate and token.
2. Receive state snapshots containing phase, history, active execution and saved contexts.
3. Send type=start; live input may include text, file_path or an explicit action_id.
4. For choice, send the current request_id and MenuChoice, including the menu paint time.
5. For question, send type=answer with the question request_id and bounded answer.
6. For approval, send the run_id and verdict approve/reject/edit. Live edits may change
   only bounded text; calendar content, action IDs and destinations cannot be edited.
7. type=cancel stops active work. Execution windows include their execution_id so an old
   window cannot cancel a newer request. Idle plus a new history entry reports completion.

Stale IDs, unoffered actions, duplicate replies and concurrent starts are rejected. Menu
choices expire after 120 seconds; approvals use expires_at. Losing all clients cancels
pending choices and rejects pending approval. Reconnection retrieves current state.
Snapshots occur at interaction/run boundaries, not every internal pipeline step.

## Checks

```bash
make check
make ui-check
make ui-build
npm --prefix shell exec -- playwright install chromium
npm --prefix shell run test:capture
npm --prefix shell test
BLOOM_MODE=live BLOOM_REAL_MODEL=0 npm --prefix shell test -- --grep 'live mode writes|execution windows reopen'
```

Use npm --prefix shell test: the connector fixture requires shell/ as its working directory.
make browser-setup is required for its native messaging check. Playwright manages its own
Chromium; BLOOM_CHROMIUM_EXECUTABLE is an optional path to an installed binary on your machine.
Generated contracts are committed; regenerate with npm --prefix shell run contracts, never
edit src/contracts.generated.ts manually. UI tests use isolated logs and temporary outputs;
artifacts under shell/test-results/ are ignored.

Default tests cover demo, layout, copy/edit/save, quiz, approval expiry, processing, keyboard,
retry and disconnection. The two explicit live cases write actual notes and recover saved
windows/questions without a model. See [advanced checks](../docs/local-assistants.md#checks-and-reproduction)
for real inference, Firefox and native WebKit/GNOME/X11 validation. No native compilation
should overlap real inference on low-memory machines. The latest measured checks are in
[refinement evidence](../docs/evidence/ui-refinement.md); they are dated observations, not a
claim of complete platform compatibility.
