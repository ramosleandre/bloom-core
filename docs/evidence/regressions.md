# Regressions caught (O2)

> At least 3 regressions caught by tests, documented before end of March; at least one case where CI blocked a broken PR before `main`.
> The guide: *"A test that has never caught anything proves nothing; a test that stopped a broken release proves everything."*

## Regressions caught by a test

| Date | What broke | Test that caught it | PR | Fix |
|---|---|---|---|---|
| 2026-10-23 | Pressing Escape immediately after opening a pie could leave it visible while the scheduled focus callback had not run | Playwright keyboard navigation and Escape test | Local development | Set initial focus in a layout effect and capture Escape at the document while the dialog is mounted |
| 2026-10-23 | React recaptured the cursor after the native shortcut had already stored the invocation position | Background native-trigger integration test against the real Python bridge | Local development | Mark native triggers as already prepared; keep fresh capture for button launches |
| 2026-10-23 | Concurrent D-Bus signal polling could consume a synchronous shortcut-registration reply, causing a timeout | Private-bus Rust ↔ GJS session contract test | Local development | Serialize method calls and signal dispatch on one worker thread; verify registration, activation and client-disconnect cleanup |
| 2026-10-23 | Installing/enabling the extension could appear successful while GNOME's master switch still disabled all user extensions, leaving Bloom on the limited fallback | GNOME launch-check regression tests, reproducing the user's `The name is not activatable` report | Local development | Probe the live service before the GNOME launch/build and report the master switch, missing service or failed extension explicitly |

## PRs blocked by CI

| Date | PR | CI step | What was broken |
|---|---|---|---|

## Integration issues caught during validation

| Date | Check | Issue | Fix |
|---|---|---|---|
| 2026-10-23 | Native `make ui` launch | The JavaScript API had resolved to Tauri 2.12 while Rust 1.86 selected the compatible Tauri 2.11 crate; the CLI reported a minor-version mismatch | Pin the Rust crate, JavaScript API and CLI to the 2.11 release line; both native webviews and the UI checks were revalidated |
| 2026-10-23 | Actual GNOME session service probe | `disable-user-extensions` was true and Bloom was INITIALIZED/disabled, so no session-bus service existed | Turn on extension support and enable Bloom; verify ACTIVE, protocol 1 and actual global pointer reads before native UI validation |

## Local assistant increment (2026-12-18)

- Native capture tests found that an isolated Chromium user-data directory searches for its
  native messaging manifest inside that directory. Registering the manifest in the isolated
  test profile fixed the test; the production installer also supports ordinary browser locations.
- CPU inference validation found a missing runner in the initial streamed runtime extraction.
  Include the root CPU runner and safe internal library links, atomically replace executables,
  and verify an actual generation before reporting model setup successful.
- Add a capture request ID and ignore late responses so a timed-out browser request cannot
  be reused for a later run. The host integration test injects a stale response before the valid one.
- Core regression tests cover mismatched approvals and failed ActionResults; note tests verify
  that model-context truncation does not truncate the note being saved.

- Actual Firefox AT-SPI tests caught an undefined PROTECTED state, a GJS Accessible/Text
  method-name collision, and selected embedded-object placeholders. Use PASSWORD_TEXT role,
  explicit Text interface methods, skip object placeholders and preserve multi-paragraph
  selections. The desktop test passed with GNOME accessibility enabled and default Firefox
  automatic activation; it uses no browser add-on or simulated copy keys.

## Content and execution-window follow-up (2026-12-19)

- User tests exposed A/B/C/D quiz placeholders, repeated definition lists, wrong language
  and unfaithful paraphrases. Format-only smoke tests were insufficient. Actual content
  review led to source-index selection, source-derived cloze answers, explicit wrong-answer
  fields and guided readings. Twelve reviewed outputs and limitations are recorded in
  reading-quality.md and lab/results/2026-12-19_reading-quality/.
- A model comparison overlapping another resident model and compilation exhausted RAM/swap;
  kernel logs confirmed a global OOM killing VS Code. Isolated memory scopes, per-request
  admission, single-model/request scheduling, immediate unloading, one Cargo job and a
  three-view native limit now protect the tested paths. Larger 3B test weights were removed.
- Actual Tauri tests established that WebDriver's window-close command leaves a native host;
  use native closure for lifecycle checks. The final test exercises Activity recreation,
  saved context, follow-up, native trigger restoration and active-window protection.
- Live browser tests caught technical action IDs shown in Activity for explicit actions
  outside the top-three menu. Catalog labels and execution records now cover those actions
  and cancellations before preparation. Standalone context wrapping and dark input styles
  were also verified. The mock demo remains covered by its original regressions.

- Subsequent user feedback: the fixed 2,750 MiB available-RAM check blocked normal desktop
  use. Remove it from both startup and generation. HTTP/launcher regression checks simulate
  512 MiB available while retaining bounded runtime settings, without loading model weights.

## Discreet processing follow-up (2026-12-19)

- Native tests caught input-shape updates on a never-displayed GTK overlay aborting in Tao;
  realize the hidden surface before changing its input shape. WebKit's default 200-pixel
  height request also prevented the small status size; an isolated GTK probe established
  the minimal widget request needed. Both fixes passed actual native checks.
- Serialize native transitions with async command dispatch, skip stale frontend transitions
  and stop polling when processing ends. Controlled HTTP tests verify cancellation of held
  generation and ensure its late response does not reopen a cancelled execution.
- Persist the original start request for retry before capture succeeded, without duplicating
  an observation's text. Python restoration and real missing-file retry/write checks cover it.
- Simulated crashes must terminate the Python test child directly: killing only the uv
  wrapper can forward a graceful shutdown and never exercise an abrupt disconnection.
- GNOME ignored physical XWayland pointer warps while X11's cached coordinates changed.
  Native tests report that distinction and exercise desktop-root tracking independently;
  they do not infer a working physical GNOME movement test from the X11 cache.

Commands, resource reports and limits: [processing flow evidence](processing-flow.md).

## Active context and foreground follow-up (2026-12-19)

- Returning to an older Firefox tab reproduced an active game title paired with both its
  selection and a hidden lesson's selection. Capture traversed all tab documents. Restrict
  it to one showing document, verify the document/frame identity and recheck focus afterward.
  Eleven capture-tree tests and actual Firefox AT-SPI/extension and Chromium multi-tab checks pass.
- Background focus requests alone did not guarantee a result appeared over the active app.
  Use temporary presentation priority and release it on focus or when another execution
  is presented. Actual native tests now use a competing application and inspect the exact
  native window before WebDriver can focus it. New/restored result presentation and priority
  release passed on both GNOME and forced X11 paths.
- Native result windows share a title, so title-only test activation can target the wrong
  saved result. Identify the new window by its PID group and native ID; inspect actual WM
  properties. All explicit activation is limited to the isolated test's own windows.

Reproduction, raw resource observations and remaining limits:
[active context evidence](active-context-foreground.md).

## Model instruction development (2026-12-19)

- Actual-model checks rejected a task-last request layout: the model translated French
  answer phrases instead of copying them, then omitted mandatory fields during quiz repair.
  Restore the previous task-first layout. Raw failed attempts are retained, not counted as
  successful results. Other checks exposed unsupported availability, modified names and
  unreliable dates despite valid output formats. These semantic issues remain open.
- Two controlled HTTP cases cover actual instruction/source transmission and preservation
  of JSON mode and immediate model unloading. They test the adapter request, not the model's
  compliance or resistance to instructions embedded in a passage.

Retained outputs, failed experiments and interpretation:
[model instruction evidence](prompt-instructions.md).

## Interface refinement (2026-12-19)

- Review found that placing manual context below the entire history would bury it after
  100 runs. Keep its compact disclosure above the list; a minimum-size test checks that
  both the first result and manual context remain visible with 100 entries.
- New interaction checks retain source search, separate technical diagnostics, direct
  result opening, safe editing, copying/saving, short/long answer correlation, duplicate
  prevention, approval expiry/readonly calendar review and complete quiz answers.
- The native harness waited for an old uppercase label through innerText, which reflects
  CSS text conversion. Wait for actual Core connected status; mode copy now uses ordinary
  case directly. Actual GNOME/X11 runs pass; the failed initial run is retained separately.
- Six original/final pie images are byte-identical and the original pie component/styles
  are unchanged. Existing shortcut, keyboard, processing, retry and disconnect regressions
  pass alongside real file/history recovery and native foreground/lifecycle checks.

Exact results and limits: [interface refinement](ui-refinement.md).

## Capture recovery (2026-12-20)

- Unsupported Discord capture left an explicit-input question pending; switching apps and
  using the shortcut restores the same request. The previous "try again" message hid the
  cancellation requirement. Clarify it and add bridge tests for manual and cancel recovery.
- A real formatted Firefox fixture exposed a missed bug: embedded bold/link objects caused
  the selected paragraph to be discarded in favor of another unselected paragraph. Resolve
  inline objects with AT-SPI Hypertext while retaining partial ranges and active-document
  guards. Unreadable selections now require input rather than a different paragraph.
- Sixteen reader cases and actual Firefox native/extension full/partial/multi-paragraph/
  older-tab checks pass. A foreground Firefox + Tauri controller probe retains the rich
  selection while the preparation status runs. No model weights or pie changes were needed.

Details and limits: [capture recovery](capture-recovery.md).
