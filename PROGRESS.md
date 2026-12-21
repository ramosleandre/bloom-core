# Bloom project status and handoff

Last verified: 2026-12-20. This file describes the shared project state, not a developer's
machine. All commands run from the repository root (the folder containing Makefile).
Start with [Getting started](docs/getting-started.md) on a new checkout. Product milestones:
[roadmap](docs/roadmap.md). Historical validation is linked below; a PASS on that date is
not a claim that the same check has run on every teammate's machine.

## Current state

The Python mock demo and an explicit Linux live mode coexist. Live mode captures browser
context, ranks three suggestions with rules, prepares local actions, asks for clarification
or approval, and records results. Core contracts remain unchanged by these increments.
Linux/Fedora GNOME and X11 paths have been exercised. macOS is the product target, but a
complete Mac/Windows release, standalone packaging and bundled Python are not validated.

The interface uses a global pie, discreet cursor-following preparation status and dedicated
question/approval/result windows. Activity restores saved executions and their original
context. The main window can stay minimized. Closing it exits Bloom.

## Completed and verified

- On-demand Firefox/Chromium capture through native messaging, plus Firefox AT-SPI fallback.
  Active-document/title/focus checks exclude retained selections in hidden tabs. Explicit
  text and local .txt/.md/textual PDF input remain available when capture is unavailable.
- Eight actions: reply draft, calendar export, summary, translation, note, guided reading,
  revision sheet and quiz. Approved note/draft/.ics files are real local artifacts. No mail
  is sent or online calendar modified. Notes do not need a model.
- Local-only Ollama generation, downloaded-model verification, no remote/cloud fallback.
  The default model is qwen2.5:1.5b; no training or automatic learning is implemented.
- Bounded source-excerpt reading formats and source-derived quiz answers. Invalid structured
  responses have at most one repair attempt. Actual relevance remains limited; see below.
- Frozen context, correlated input/approval, bounded edits, cancellation, failure auditing,
  saved-context retry and recovery. Up to 100 execution snapshots and three native execution
  windows; an active question is protected when older saved views are released.
- Non-focusing click-through progress, shortcut cancellation controls, disconnect handling,
  foreground completion/reopening over another app and release of temporary window priority.
- Task instructions centralized in src/bloom/surface/prompts.py; model output formats,
  inference budgets and human approval requirements are documented and unchanged by UI work.
- Activity-first UI with date groups, source search, direct result opening and separate
  technical details. Manual context/all eight actions stay accessible above a long history.
  Compact execution views retain safe formatting, edit/copy/save, questions and approval.
  Preferences retain existing controls and persistence.
- Original brand, palette, font family and pie preserved in the refinement. New rules live
  in shell/src/workspace.css. Six before/final pie images match byte-for-byte; original
  styles/PieMenu and App's capture/IPC/shortcut/pie/controller code are unchanged by that phase.
- Pre-push ignore audit: environment variants, root Python build/distribution/coverage
  artifacts and npm debug logs are excluded. Configuration example, lockfiles, generated
  contracts and dated evidence remain versionable. Representative git check-ignore checks
  pass; no ignored files are already tracked. make check remains green with 85 tests.

## Work in progress

Capture investigation complete (2026-12-20). The user reported recovery after supplying
manual text following an unsupported Discord capture. Bridge tests confirm that this
question stays pending across app switches until answered/cancelled; the shortcut restores
it. The fallback message now explicitly explains cancelling before a fresh browser capture.

A separate real Firefox rich-text bug was reproduced and fixed: inline formatting/link
objects no longer cause a selected paragraph to be dropped or replaced with unselected
text. Full/partial native and extension selections, older-tab isolation and a combined
foreground-Firefox/Tauri trigger-controller probe pass. Tests use synthetic content and no
real model. Pie/styles and native implementation were not changed. Details:
[capture recovery evidence](docs/evidence/capture-recovery.md). No investigation task remains running.

## Remaining priorities and known limitations

1. **P1 — semantic quality.** Drafts can invent availability, translations can alter names,
   extracted event dates need source verification, and quiz alternatives can be weak.
   Prompt improvements alone have not established an overall relevance gain. Review real
   user passages and agree acceptable results before training/model changes.
2. **P1 — reading/long documents.** Reading modes use selected excerpts, not fluent synthesis.
   The renderer prioritizes the first sentence and explicit conclusion/uncertainty markers,
   sometimes overriding useful model choices. Generation sees at most 4,000 UTF-8 bytes (the
   start of the text, plus the app, title and URL);
   capture/import is limited to 48,000 characters and PDF to 20 pages. Chunking/OCR remain open.
3. **P1 — broader validation.** Signed-in Gmail/Outlook layouts, other sites, longer histories,
   longer memory soak runs and mixed-DPI/multiple monitors need further testing. GNOME
   ignores simulated pointer warps in automation: physical mouse-following remains a manual
   check; desktop-root movement passed on X11.
4. **P1 — distribution.** Permanently signed Firefox add-on, sandboxed browser packages,
   standalone packaging and validation on teammates' machines remain open. The current
   GNOME adapter targets Shell 46. Unsupported/ambiguous capture requests explicit text.
5. **P2 — wider scope.** macOS/Windows, Writer/native Adobe capture, richer date/time UX,
   real mail/calendar integrations and undo. Local PDF import is independent of the reader.

## Memory safeguards

An earlier global OOM occurred when two loaded model engines overlapped native compilation.
The project model launcher now uses a Linux user systemd scope with MemoryHigh=1600M,
MemoryMax=2G and MemorySwapMax=128M, one model/request and immediate weight unloading.
There is no fixed available-RAM threshold blocking normal requests. Native compilation
uses one Cargo job. Never overlap native compilation and real inference on a small machine.
An independently managed model service needs its own limits.

The final combined browser checks reached their 1,100 MiB cap with 15 max events and no OOM
or kills. Native GNOME/X11 checks peaked at 669,167,616 / 693,637,120 bytes with no OOM/kills.
These finite checks do not prove absence of long-duration leaks. The recorded validation
ended with no resident model weights and no active test scopes; that observation does not
mean a teammate's model server is already running.

## Tests and validation record

| Check | Latest recorded result |
|---|---|
| make check | PASS (Dec 20): formatting, lint, typing, four architecture contracts, 85 Python tests |
| make ui-check / make ui-build | Check PASS Dec 20; production frontend build PASS Dec 19 (UI unchanged by capture fix) |
| npm --prefix shell run test:capture | PASS (Dec 20): 16 active-document/selection/identity/rich-text cases |
| Capture recovery | PASS (Dec 20): manual completion/cancellation releases pending request for fresh Firefox capture |
| Actual Firefox capture | PASS (Dec 20): native AT-SPI and extension document/full/partial inline/multi-paragraph/older-tab checks |
| Combined native capture probe | PASS (Dec 20): real Firefox rich selection through Tauri trigger/controller with progress overlay; physical key not synthesized |
| Default browser suite | 18 PASS; three opt-in live/model cases skipped |
| Two explicit live cases | 2 PASS separately: edited note file and result/source/question recovery |
| Native WebKit GNOME + forced X11 | Both PASS: file/window lifecycle, foreground, cancellation, status/menu restoration; X11 movement PASS |
| Visual preservation | Six identical original/final pie renders; reviewed main 1320×900 / 760×620 and execution 560×680 / 400×420 |
| Documentation cleanup | PASS: 58 Markdown files checked, no personal home paths, all local link targets exist; shell Markdown formatting and make check pass; no application code changed |

UI refinement results above are dated Dec 19. The Dec 20 correction reran Python/frontend
checks, expanded reader/bridge tests, both real Firefox paths and a combined native capture
probe. Full UI suites, native Rust builds/unit tests, wheel assets and actual-model inference
retain earlier evidence. No weights were loaded by these capture checks. Structural reading
PASS results do not establish semantic relevance.

| Evidence | Content |
|---|---|
| [Local assistants](docs/evidence/local-assistants.md) | Capture, generation, real local artifacts and original setup checks |
| [Reading quality](docs/evidence/reading-quality.md) | User-feedback fixes, actual outputs, execution windows and memory incident |
| [Processing flow](docs/evidence/processing-flow.md) | Cursor status, GTK corrections, retry/disconnect and native checks |
| [Active context/foreground](docs/evidence/active-context-foreground.md) | Hidden-tab regression and priority over another active app |
| [Prompt instructions](docs/evidence/prompt-instructions.md) | Actual raw/displayed outputs, rejected experiments and remaining failures |
| [Interface refinement](docs/evidence/ui-refinement.md) | Final layout, preserved pie, browser/native checks and resource reports |
| [Capture recovery](docs/evidence/capture-recovery.md) | Pending unsupported-app input, fresh capture recovery and rich-text selection fix |

Raw synthetic results are under lab/results/ in dated folders. Historical logs may contain
machine-specific runtime paths; use the setup guides for portable commands, not those logs.

## Launch and resume

For a new machine, complete [Getting started](docs/getting-started.md) first. After setup,
start the model service if it is not already running, in its own terminal:

```bash
make model-serve
```

In another terminal at the repository root:

```bash
make ui-live-gnome
# Full X11 session: make ui-live
```

Verify make gnome-status on your machine when using GNOME; no adapter/service state from
another developer's machine carries over. Restarting the UI rebuilds/loads frontend changes;
existing saved results are preserved, not regenerated. No duplicate model server is needed.

Manual acceptance: select text in an article, trigger Ctrl+Space, choose an action, answer
questions/review any save, then reopen the result by clicking its Activity row. Use the
information control for diagnostics. Repeat while the main window is minimized; while an
operation runs, use another app and verify that the ready result appears in front. Check
Another action on this context, cancellation, retry, preferences and physical cursor following.

Portable verification commands and prerequisites are in
[Getting started](docs/getting-started.md#checks-before-a-pr) and
[advanced live checks](docs/local-assistants.md#checks-and-reproduction). Playwright manages
its own Chromium installation; an optional BLOOM_CHROMIUM_EXECUTABLE must reference a binary
on the current machine. There is no required developer-specific browser/cache path.
