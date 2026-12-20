# ADR 0013: Grounded reading results and bounded execution windows

Date: 2026-12-18. Status: accepted for implementation; validation tracked in PROGRESS.md.

## Problem

The first live increment validated transport and completion but accepted A/B/C/D quiz
placeholders, verbose repetitive answers and inaccurate paraphrases. User testing exposed
these semantic failures. A larger local model also produced an inaccurate paraphrase; size
alone is not a fidelity check. Comparing models while compiling exhausted the host's RAM
and swap and caused a global OOM event. Returning to the main window for every question
also interrupts the intended shortcut-based workflow.

## Decision

- Keep the existing core ports unchanged. Prepare reading results in Surface with explicit
  task-specific validation. Summary and revision sheets select actual source sentences;
  the model chooses indices, while displayed facts are verbatim extracts. Preserve the
  subject and explicit uncertainty/conclusion cues. Label these results as source excerpts.
- Quiz preparation asks for exact evidence, a concept within it, and real distractors.
  Surface constructs the masked question and the correct answer from that evidence.
  Reject placeholders, duplicates, nonexistent evidence and mismatched answers. This is a
  basic source-based cloze quiz, not an evaluated higher-order reasoning assessment.
- Explanations also use a guided source reading after actual tests found inverted actors
  and wrong languages in generated paraphrases. Source selection, neutral reading prompts
  and bounded excerpts preserve facts; this does not provide outside definitions or fluent simplification.
- A failed structured response gets at most one repair attempt. Invalid output fails clearly.
- Give each live execution a stable interface identifier, separate from the existing core
  run ID. Questions, approval and results use a dedicated Tauri window. Capture completes
  before focus moves. Activity can recreate a closed result window without rerunning it.
- Save up to 100 context snapshots alongside the existing audit in a user-only atomic JSON
  file. This extends D's transport/storage, without modifying RunState or contracts.py.
- Keep at most three native execution windows. Opening a fourth releases the oldest result
  view, retaining its saved data and protecting any current question window. Closing a
  question window does not approve or cancel; it can be reopened until timeout.
- Support headings, lists, bold and inline code via inert React elements. No raw HTML,
  image fetches or executable links from model/source output. No new UI dependency.
- Keep the small 1.5B default. The project Linux model launcher uses a separate user systemd
  scope with MemoryHigh=1600M, MemoryMax=2G, MemorySwapMax=128M, one loaded model and one
  request. Keep the runtime cap; do not gate startup or requests on a fixed available-RAM threshold.
  Requests unload weights immediately and use a smaller context/batch. External Ollama
  services have their own operational limits. Never overlap native builds and inference
  during verification on this host.

## Consequences

Extractive results prioritize fidelity over fluent synthesis and may omit important details.
The sentence selection itself still needs evaluation. Quiz difficulty is deliberately basic.
Source selection can omit important details; no universal relevance claim is made. Whole-document processing remains outside this increment.
Cold model loading adds latency, but avoids retaining weights between unrelated desktop work.
Linux uses its existing systemd installation; other OS resource limits need separate validation.

Dynamic window creation uses an async command following the
[Tauri WebviewWindowBuilder guidance](https://docs.rs/tauri/latest/tauri/webview/struct.WebviewWindowBuilder.html).

## Follow-up: remove available-memory admission

User testing showed the 2,750 MiB admission threshold blocked ordinary use on the target
desktop. Remove it at both startup and generation. Keep bounded consumption and sequential
verification rather than rejecting requests based on a transient system memory reading.
Regression checks simulate 512 MiB available without loading any real model.
