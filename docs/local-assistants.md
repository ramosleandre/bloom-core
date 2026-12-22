# Local message and reading assistants

For a fresh checkout, follow [Getting started](getting-started.md) first. Commands here run
from the repository root. The live mode uses real input, a local model and local artifacts. The existing mock demo
remains available through make ui / make ui-gnome / make run.

## First-time setup on Fedora

Requirements: uv, Node 20.19+, npm, Rust/Cargo 1.86+, GTK3/WebKitGTK4.1 development libraries,
and GJS. Textual PDF import additionally uses pdftotext (Fedora package poppler-utils).

```bash
make ui-setup
make doctor
make capture-setup  # GNOME accessibility, once; no screen reader is started
make model-setup
make browser-setup
```

The model installer streams the official Ollama CPU runtime into ignored .bloom/runtime,
downloads qwen2.5:1.5b into .bloom/models, and tests that it loads. Allow at least 1.2 GB of
free disk space (more space is needed for native development builds). The initial download
uses the network; generation is loopback-only and Ollama cloud is disabled.

Load the browser extension once as described in [the connector instructions](../shell/browser-extension/README.md).
Chromium's unpacked extension survives browser restarts in the configured profile. Firefox
release builds require signed add-ons for permanent installation: this development build
uses about:debugging and must be reloaded after Firefox restarts. AMO signing/distribution
is an outstanding release task. The independent AT-SPI path does not require an add-on. With standard GNOME accessibility
enabled, Firefox 137 was checked on an actual desktop window using its default automatic
accessibility setting: document, selection and multi-paragraph capture passed. Its coverage
still depends on the application accessibility tree and is not universal.

For a different model set BLOOM_MODEL consistently for model-setup and the app. Configuration
also supports BLOOM_OLLAMA_URL (HTTP loopback only), BLOOM_OUTPUT_DIR and BLOOM_AUDIT_PATH.
No hosted-model API key is required or used. Before sending context, the generator checks
model metadata and rejects cloud/remote models; this build supports downloaded GGUF models.

## Launch

After a machine restart, start the local model in a separate terminal if it is not running:

```bash
make model-serve
```

On Fedora the project launcher uses a separate user systemd memory scope (2 GiB hard limit,
128 MiB swap limit), one loaded model and one request. It does not require a fixed amount
of available system RAM to start or submit a request. Weights unload immediately afterward.
An independently managed Ollama server has its own resource limits.
Desktop launches default to one Cargo compilation job. Avoid running native builds and model
evaluations together on machines with limited RAM.

Then on GNOME Wayland:

```bash
make ui-live-gnome
```

This verifies the existing GNOME shortcut/cursor helper before launching. Other supported
Linux/X11 development sessions can use make ui-live. Browser-only development uses
make ui-live-preview. The --live flag takes precedence over BLOOM_MODE in .env.

## Actual interaction

Focus a normal HTTP(S) page in Firefox/Chromium and press Ctrl+Space. The connector answers
only on demand and only from its focused browser. Selected text wins over the main document.
Gmail-like visible message bodies precede generic article/main content. Exact website layout
support must be verified; account-specific Gmail/Outlook compatibility is not inferred from
the synthetic browser tests. No automatic Ctrl+C, remote desktop input or screenshot portal is used.

The accessibility fallback reads only one showing browser document. Retained selections in
hidden tabs are excluded. Document/frame title and focus checks reject stale or ambiguous
trees instead of attaching another tab's text to the current title. Split views, untitled
documents and custom titlebars can therefore require explicit text.

The source is frozen for the run and shown in an expandable context preview. Missing capture
opens a text input clarification. Explicit text or a local .txt/.md/.pdf path is available
from the context panel. PDF import covers the first 20 pages, up to 48,000 characters; scanned
PDFs require future OCR support. The model sees a conservative 4,000-UTF-8-byte context: the
app, title and URL, which always keep at least a tenth of it so that a long email is still
recognized as an email, and the most useful sentences of the text, with a gap mark where text
was left out. Code, logs and tables keep their beginning. The UI discloses truncation. Notes preserve the
full captured text. Whole-document synthesis and chunking remain future work.

A missing-context question remains attached to its original action. Switching from an
unsupported application to Firefox does not replace that pending request: the shortcut
reopens it. Provide text to finish it, or use Cancel current action, focus Firefox/Chromium
and press the shortcut for a fresh capture. Merely closing the question window does not cancel.
Native Firefox capture reconstructs inline formatting/link text within the active document;
if a selected range cannot be read, it requests input rather than substituting another paragraph.

Capture and preparation show a small cursor-following status bubble after a brief delay.
It lets clicks pass through, does not take focus and disappears for questions, approval,
results, cancellation or disconnection. A quick action can finish without showing the bubble.
Each live execution opens its own native window when it needs an answer, approval or has a
result/error. Answering a question hides the window while preparation continues; the result
reopens it automatically. The main window can stay minimized throughout.
New and restored execution windows temporarily take priority over ordinary apps. Their
above-window priority is released on focus or when another execution is presented, so
saved results do not form a stack of pinned windows.
Closing an execution window does not approve or cancel the action; use Cancel explicitly.
Questions still time out. Reopen an active action with Open current action; open a finished
entry directly in Activity. The information control beside it opens technical details. The result and its original context are
restored without rerunning generation, including after restarting Bloom. Up to three execution
windows stay open; an older saved result view is released when opening another, while the
active question is protected. The underlying results remain in history.
Escape closes a native execution window without cancelling it. A finished result also offers
Another action on this context, so the captured text can be reused for any catalog action
without returning to the main window; each follow-up has its own execution and approval.
While an execution is waiting, Ctrl+Space restores its question/approval. During generation
it opens compact cancellation controls instead of starting another run. When the pie itself
is open, the shortcut dismisses that menu. Errors offer Retry this action, using the frozen
captured text or the original file request. No new browser capture is needed for that retry.
Losing the Python connection stops the bubble and opens a reconnect notice for interrupted
work; restarting a crashed Python process still requires the launcher.

The eight actions are reply drafting, calendar preparation, summary, translation, note
saving, passage explanation, revision sheet and quiz. Fast content rules supply three pie
suggestions; all eight can be chosen explicitly from the main window. Scores are heuristic
weights, not calibrated model confidence. Local generation starts after action selection.

- Drafting asks what you intend to say. Instructions forbid invented availability, but
  the model can still produce it: review the draft. The exact
  draft can be edited before approval. Approval saves a Markdown draft, never sends mail.
- Calendar preparation extracts a proposed title and explicit dates. Missing/ambiguous
  times request clarification with a UTC offset. Approval writes an .ics file; it does not
  modify an online calendar. Instructions prohibit guessed dates/durations, but the model
  can still return incorrect valid dates or offsets; verify them against the source.
- Notes and drafts write user-only, exclusive files with action-controlled names under
  BLOOM_OUTPUT_DIR (default .bloom/outputs). Refusal/expiry/cancellation writes no artifact.
- Reading actions display the verified prepared result. Quiz responses are schema-validated before
  showing interactive questions and corrections. Results can be copied, edited or saved
  as a note. Previous results can be selected and remain available through the audit history.

Following real user feedback, summary and revision-sheet output now consists of selected
source excerpts. The model selects important sentence indices; displayed facts are copied
verbatim, with a short summary budget and connected sheet sections. The UI labels this mode.
It favors fidelity over fluent synthesis and can still omit important details. Quiz questions
are source-based sentences with a missing concept and four actual options; correction shows
the source sentence. Invalid answers are excluded, with at most one repair attempt. If only
one question can be verified, that limitation is displayed. Explanations now use a guided reading of selected source passages as well: subject, supporting
point and takeaway. This avoids actor reversals observed in small-model paraphrases; it is not
a fluent simplification or an external explanation of unfamiliar concepts.
Result formatting supports headings, lists, bold and inline code without rendering raw HTML
or fetching embedded images.

Context snapshots for the last 100 executions use a user-only atomic file alongside the audit
(`.bloom/audit.executions.json` by default). Model/source text stays local. Existing activity
entries from before snapshots can reopen their result but have no saved original context.

The model is small and local: quality and speed need measurement on actual reference tasks.
No top-three accuracy claim is made for this prototype. An unavailable model fails clearly;
it is never replaced by a fabricated result or a cloud request. Note saving needs no running model.

## Memory and the optional decision model

Bloom remembers which action was chosen, where and on what kind of text, so the usual action
comes first next time. The Memory page in the main window shows every entry and can forget one
or all, turn memory off, keep preferences (tone, language, signature) and list private places
where Bloom reads nothing; password managers are always private. Without the browser connector a
page has no address: once a private website is listed, such pages are not read. Secrets found by
rule are replaced before anything is written; about one in four was missed on our blind set. The
file is `.bloom/memory.sqlite3`, user-only.

An optional local decision model labels the kind of text and whether it is intimate (then no
excerpt is kept). Install it once in the Ollama server Bloom uses:

```bash
ollama pull laya:322m-multilingual-bf16   # 658 MB, Apache 2.0
```

Set `BLOOM_SYSTEM1_MODEL` to use another local model with the decision capability, or to an
empty value to use the rules alone. A model that is missing, remote or slower than 0.4 s is
ignored for that run. It was tested with Ollama 0.40.6; the project runtime is not tested yet.
Measured quality is low (see `docs/evidence/perf.md`): treat the labels as hints.

## Checks and reproduction

```bash
make check
make ui-check
make ui-build
npm --prefix shell run test:gnome
npm --prefix shell run test:capture
make browser-setup
npm --prefix shell test
BLOOM_MODE=live BLOOM_REAL_MODEL=0 npm --prefix shell test -- --grep 'live mode writes|execution windows reopen'
make browser-test-firefox
BLOOM_FIREFOX_NATIVE=1 make browser-test-firefox  # visible isolated window, AT-SPI without add-on
BLOOM_MODE=live BLOOM_REAL_MODEL=1 npm --prefix shell test -- --grep 'actual local model'
uv run python lab/reading/quality.py   # actual local inference, run without native compilation
```

The flow browser tests hold/release a fake local model response through the real Python
pipeline: progress timing, result reveal, cancellation, retry and disconnect need no weights.
The optional native check tests focus/geometry and menu restoration. X11 cursor movement is
checked with BLOOM_NATIVE_X11=1; GNOME can ignore simulated physical pointer warps and reports
that limit explicitly. Move the real mouse to verify that GNOME desktop path manually.
Build first, then run separately from real inference:

```bash
systemd-run --user --scope --collect --unit=bloom-native-check \
  --property=MemoryMax=1100M --property=MemorySwapMax=128M \
  uv run python shell/scripts/test_native_execution.py
# Repeat through X11's desktop-root cursor path, without the GNOME adapter:
systemd-run --user --scope --collect --unit=bloom-native-check \
  --property=MemoryMax=1100M --property=MemorySwapMax=128M \
  env BLOOM_NATIVE_X11=1 uv run python shell/scripts/test_native_execution.py
```

The Firefox check additionally requires the official geckodriver executable at
.bloom/tools/geckodriver, uses /usr/bin/firefox, and an isolated headless profile. It loads
only a synthetic local course page. CI covers the Chromium connector and the real-note UI
path; model weights and real inference are not downloaded in ordinary CI. HTTP-protocol
unit tests use a local test service; actual model smoke runs are recorded separately.

## Compatibility limits

Firefox 137 and the installed Chromium testing binary were exercised with actual extensions
and native messaging, on a synthetic article and selection. Normal user-profile extension
loading is a one-time manual setup step. No claim is made yet for every website, sandboxed
browser package, Writer or native Adobe capture. Current Adobe desktop releases require a
supported Windows/macOS environment. Direct local PDF processing is independent of its reader.

## Bridge additions

The existing authenticated WebSocket keeps start/choice/approval messages. In live mode:

- start optionally supplies bounded text, an explicit local file_path, or an explicit
  action_id from the fixed catalog. Missing input triggers automatic capture.
- answer supplies the current question request_id and a nonempty bounded answer. Stale
  answers are rejected. Questions time out and cancellation never approves an action.
- cancel stops the active task, including generation or clarification.
  Execution windows include their execution_id so an old window cannot cancel a newer run.
- State snapshots add mode, observation, context_source, context_warning and question;
  question/preparing phases distinguish human input from local processing.
- execution_id, action_id and executions identify the active window and the saved context
  records associated with completed audit run IDs. Snapshots are limited to 100 entries.
  An optional original request supports failure retry; duplicated observation text is omitted.
- Editable approvals accept only a bounded text field. Calendar payload edits and changes
  to action IDs, destinations or other arguments are rejected. Exact approved content is saved.

Types continue to be generated with make ui-build. Core contracts.py is unchanged.
