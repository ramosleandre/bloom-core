# Roadmap

> Source of truth for Bloom's progress. If a kanban exists, it copies this file, and this file wins in case of disagreement.
> A checked box = the definition of "done" in `AGENTS.md` is met.
> Tags: who `[A]` `[B]` `[C]` `[D]` `[All]`; evidence for the track `{O1}` `{O2}` `{PERF}` `{EXP}`. Track deadlines are in bold; evidence is filed in [`evidence/`](evidence/README.md).

## Where we are

- Current version: **v0.0, foundation**
- Next product checkpoint: **December 20**, real vertical slice; the reference Mac remains unvalidated.
- Earlier October deliverables below remain open until actually reviewed and completed.
- Last updated: 2026-12-19

### Local assistants increment (2026-12-18)

- [x] Real local note/draft actions, editable approval and local artifact results
- [x] Local-only context assembly and a real Ollama generation adapter
- [x] Message and reading actions, clarification and interactive quiz UI
- [x] Firefox/Chromium connector: actual native-host selection/document capture on synthetic pages
- [x] Live UI note creation checked against the actual saved file
- [ ] Permanently signed Firefox extension distribution
- [ ] Account-specific Gmail/Outlook layout validation and whole-document chunking
- [ ] Writer, native Adobe and other-platform capture validation

Setup and honest limits: [local assistants](local-assistants.md).

### User-feedback follow-up (2026-12-19)

- [x] Per-execution native window for questions, approval and results; Activity reopening with saved context
- [x] Native lifecycle check: actual saved file, closing/reopening, pending question recovery and cancellation
- [x] Bound execution views to three, preserve the active question, use an isolated memory-bounded model launcher
- [x] Safe formatted result rendering and readable action labels for explicit and cancelled actions
- [x] Local-model content review on three synthetic French passages and consolidated evidence for 12 outputs
- [x] Discreet cursor status during capture/preparation; windows for questions, approval and results
- [x] Shortcut cancellation controls, frozen-context retry and abrupt-disconnect handling
- [x] Real native status focus/dimensions, interactive menu restoration and X11 cursor movement
- [ ] Manual physical cursor following on GNOME and physical mixed-DPI/multi-monitor validation

Flow checks and remaining limits: [processing flow evidence](evidence/processing-flow.md).

- [x] Isolate active browser documents from hidden-tab selections; title/focus identity guards
- [x] Firefox native/extension and Chromium older-tab regressions; 11 capture-tree checks in CI
- [x] Foreground completion/reopening over a separate active app; release temporary priority on activation

Evidence: [active context and foreground results](evidence/active-context-foreground.md).

### Model instructions (2026-12-19)

- [x] Centralize task instructions; clarify fidelity, language, concision and existing JSON fields
- [x] Inspect actual local-model reading and direct-task outputs; record failures as well as valid formats
- [ ] Resolve omitted reading mechanisms, weak quiz distractors and invented draft details

The instruction increment does not establish improved overall relevance. Scope and observed
limits: [model instructions](model-instructions.md) and [evidence](evidence/prompt-instructions.md).

### Interface refinement (2026-12-19)

- [x] Activity-first layout and compact manual input, readable execution windows and preferences;
  preserve the existing brand, pie and full execution flow
- [x] Six unchanged pie renders, source/style preservation and readable native minimum sizes
- [x] Browser/live file-history regressions and actual GNOME/X11 lifecycle checks

Scope: [design proposal](interface-design-proposal.md). Validation:
[UI refinement evidence](evidence/ui-refinement.md).

- [x] Teammate setup/handoff: portable documentation paths, fresh-checkout guide, current
  demo/live/UI/IPC instructions and explicit validation limits; local links and checks pass
- [x] Pre-push ignore audit: private/generated artifacts excluded, templates/lockfiles/dated
  evidence retained, with Git ignore checks and no already-tracked ignored files

### Capture recovery (2026-12-20)

- [x] Clarify pending missing-context questions; test manual/cancel recovery into a fresh capture
- [x] Preserve Firefox inline formatted/link selections and partial ranges; reject unreadable
  selection instead of substituting an unrelated paragraph

Evidence: [capture recovery](evidence/capture-recovery.md). The pie and shortcut behavior are unchanged.


### D prototype available

- [x] [D] Browser UI connected to the existing Python demo: real selection, approval/rejection,
  activity explanations, generated TypeScript contracts, keyboard controls and local preferences
- [x] [D] Live bridge tests and browser tests against the real pipeline, with isolated audit logs
- [x] [D] Compile the Tauri frontend and validate native main/pie windows and approval responses on Linux
- [x] [D] Transparent radial overlay with cursor positioning and a native shortcut on the
  Linux X11/XWayland path, preserving the existing Python action flow
- [x] [D] Preserve the native trigger anchor and validate a run with the main window minimized;
  use a desktop-root cursor query on Linux X11
- [x] [D] Optional GNOME 46 compositor adapter implemented and packaged; cursor/shortcut
  service, Rust client, ownership cleanup and private-bus tests
- [x] [D] Activate the GNOME adapter and verify actual Shell shortcut delivery, cursor placement
  outside Bloom and action completion while minimized through the native titlebar control
- [x] [D] Check the live GNOME service before launch and explain disabled extension support
- [ ] [D] Validate shortcut delivery with a native Wayland client focused and mixed-scale monitors

`make ui` / `make desktop` are the Tauri development entry points, including Vite hot reload.
`make ui-preview` provides the connected browser preview. The native Linux prototype has
been compiled and smoke-tested; it is not yet a packaged desktop release.
On GNOME Wayland use `make ui-gnome`, which verifies the active Shell service before launching.
The broader v0.2 macOS/hotkey/packaging
milestones below remain open.

## The principle

A vertical slice that works, then we measure, then we secure, then we integrate the best measured solution. A version does not start until the previous one's demo runs.

---

## v0.0 · Foundation (October 15 → 31)

Goal: everyone can code, CI guards the door, both October deliverables go out.

- [x] [A] Repository skeleton: core, mocks of the 4 blocks, tests, decision bench, CI, knowledge base
- [ ] [A] GitHub repository created, `main` protected, CI active {O2}
- [ ] [All] `make setup`, `make check` and `make run` green on all 4 machines
- [ ] [All] Review ADRs 0001 to 0006, at least one comment each, then move them to "accepted" {O2}
- [ ] [All] The reference use case written in one sentence, and the 8 actions listed with their floor
- [ ] [A] Measure the naive approach (a generative LLM ranks the 8 actions): 30 calls, p50 and p95 {O1}
- [ ] [A] Finalize [`hard-problem.md`](hard-problem.md) with quantified thresholds, send it to the mentor {O1}
- [ ] [All] Finalize [`evidence/research-setup.md`](evidence/research-setup.md): sources, tools in place, cadence, split of work {O1}
- [ ] [All] A first tech watch entry each in `evidence/research-log.md` {O1}
- [ ] [C] Test the Accessibility permission from a Python sidecar launched by Tauri (risk #1 of the architecture)

**End demo**: `make check` and `make run` pass for everyone; the mentor has received the hard-problem note.

## v0.1 · The core runs on fake blocks (November 1 → 15)

Goal: everyone can develop their block alone, against the others' mocks.

- [ ] [A] `contracts.py` v1 frozen, reviewed by all 4 (label `contract`)
- [ ] [B] [C] [D] Each block has its mock, faithful to the contract, and its conformance tests
- [ ] [A] A single active run at a time: a new hotkey cancels the previous one
- [ ] [A] `RunFinished` and `Feedback` events, added when their first consumer exists
- [ ] [All] Internal sharing ritual in place, first presentation logged {O1}
- [ ] [All] First review that changes a PR, logged in `evidence/reviews.md` {O2}

**End demo**: the integration test covers the four outcomes of a run, and each block runs alone against the mocks.

## v0.2 · Real vertical slice (November 16 → December 20)

Goal: on the reference Mac, hotkey, menu, action executed, for real.

- [ ] [C] Real `observe()` on macOS: application, window, selection
- [ ] [C] The 8 actions with their floor; real `execute()` for at least 3, including one `EXTERNAL`
- [x] [B] Real context: device and short-term fragments, labeled, trimmed to budget, no network (ADR 0016)
- [ ] [A] A System 1 backend (Jev or Laya) behind `DecisionPort`, alongside the rules
- [ ] [A] `generate()` (LLM) wired up for an action that writes
- [ ] [D] Tauri shell: global hotkey, pie menu (fixed positions + contextual slots), approval window
- [ ] [D] IPC bridge (local WebSocket, token, Origin) and TypeScript types generated from the contracts
- [ ] [A] Architecture diagram and data diagram up to date in `architecture.md` · **end of November** {O2}
- [ ] [A] [All] State-of-the-art note: at least 3 approaches compared, dated sources · **end of December** {O1}
- [ ] [D] README, API doc (IPC messages) and operations doc, first version · **end of December** {O2}
- [ ] [A] Baseline quality report: `make quality` · **December** {O2}
- [ ] [A] [D] PERF choice note: axis, indicators, target · **end of December** {PERF}
- [ ] [A] Note on the 2 or 3 topics to have challenged by experts · **end of December** {EXP}

**End demo**: the slice runs on the reference Mac.
**Go / no-go**: on 20 real situations, is the intended action in the top 3 at least 7 times out of 10? If not, we rethink the approach before going further.

## v0.3 · Measured decision (January → February)

Goal: choose the decision backend based on measurements, not on a preference.

- [ ] [All] A set of at least 50 real situations, annotated and anonymized (`lab/datasets/`)
- [ ] [A] Decision prototype: at least 2 backends, same set, same protocol, measurements side by side · **end of January** {O1}
- [ ] [A] [D] PERF measurement protocol written and tooled (hotkey → menu latency) · **end of January** {PERF}
- [ ] [A] Technical decision (ADR): chosen backend, rejected approaches, consequences · **end of February** {O1}
- [ ] [A] [D] Baseline measurement and tooled diagnosis: where it gets stuck · **end of February** {PERF}
- [ ] [B] Exploration prototype launched, hypothesis written beforehand · **February → April** {O1}
- [ ] [A] Expert outreach: at least 6 contacts between January and April, follow-ups included {EXP}

**End demo**: the backend comparison table, produced by `make bench`.

## v0.4 · Trust (March)

Goal: nothing risky goes through without the user, and we prove it.

- [ ] [A] Approval that expires, serializable run state
- [ ] [B] Routing by sensitivity under real conditions (`LOCAL_ONLY` fragments)
- [ ] [C] Undo (`undo`) of `REVERSIBLE` actions
- [ ] [All] Adversarial set: an injection in an email triggers nothing without approval
- [ ] [C] Critical path covered by tests, coverage rate published · **end of March** {O2}
- [ ] [All] At least 3 regressions caught and documented · **end of March** {O2}
- [ ] [D] Reproducibility test by someone outside the team · **end of March** {O2}
- [ ] [A] [D] Optimization loop 1: one change, a new measurement, the difference · **end of March** {PERF}
- [ ] [A] First exchange with an expert (brief sent 48 h before, minutes within 48 h) · **end of March** {EXP}

## v1.0 · Greenlight (April → May)

Goal: the chosen solution is integrated and measured, and every objective has its evidence.

- [ ] [A] Chosen solution integrated on `main`, before / after measurement on the October criteria · **end of April** {O1}
- [ ] [B] Memory: `remember()` and measured personalization (top-1 gain with vs. without memory). 2026-12-22: implemented and measured on synthetic sets (`docs/evidence/perf.md`); a measurement on real use remains
- [ ] [B] Exploration prototype concluded, even if negative · **April** {O1}
- [ ] [A] [D] Optimization loop 2 · **end of May** {PERF}
- [ ] [A] Second exchange with an expert, end-of-year memo · **end of May** {EXP}
- [ ] [A] Final quality report `make quality` · **May** {O2}
- [ ] [All] At least 5 public contributions, including one external · **May** {O1}
- [ ] [All] Jury rehearsal: scripted demo, all evidence in `evidence/` up to date

**End demo**: the Greenlight jury.

## Later (Tech 5, 2027-28)

None of this before the Greenlight.

- long-term memory that restructures itself (the research contribution)
- second surface (the browser): this is where we will extract the generic abstractions
- automatic triggers (scheduling, webhook), hence runs that are suspended and resumed
- MCP connectors
- more actions, extensible catalog

## Parking

Ideas proposed, deliberately not done. Format: date · idea · who · why not now.

- 2026-10-15 · generic workflow engine (DAG) · A · not before two real use cases (ADR 0006)
- 2026-10-15 · mobile, AR, voice · All · out of V1 scope
