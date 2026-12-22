# 0016 · Context memory and local labels from a small decision model

- **Date**: 2026-12-22
- **Status**: proposed by the owner of block B. The adapter in `decision/adapters/` needs the
  review of block A's owner, and the Memory page the review of block D's owner.
- **Deciders**: Swann (B)

## Context and problem

Until now block B passed on the start of a long text, with no memory and no understanding of
the text. Three needs came up together:

- A long email or course was cut after its first 4,000 bytes, so the request at the end was lost.
- The pie menu could not learn that one user always makes a quiz from course pages, or always
  translates mails from one colleague (roadmap v1.0, measured personalization).
- Comparable products remember, but in the cloud. OpenAI's Skydive (announced 2026-12-14)
  watches the whole screen and processes it remotely, with no on-device exclusion zones. Bloom's
  promise is the opposite: nothing leaves the machine, and the user sees and erases what is kept.

Rule 3 of AGENTS.md forbids the network and model SDKs in block B, and the architecture says B
does not choose actions.

## Options considered

1. **Rules only, no memory.** Simple, but nothing learns and the end of long texts stays lost.
2. **A local memory and rules, with an optional local System 1 model for labels.** SQLite from
   the standard library, extractive passage selection, and a small local classifier reached
   through `DecisionPort`, injected by `app.py`.
3. **A hosted model (Jev, or an LLM) that summarizes the screen and the memory.** Better labels,
   but the text leaves the machine, which LOCAL_ONLY fragments forbid, and it adds latency.
4. **Embeddings and a vector store.** Finds similar past texts, but needs a new dependency and
   an embedding model, for 200 entries at most.

## Chosen option

Option 2:

- `privacy.py` finds secrets by rule (keys, IBAN, card numbers, French social security numbers,
  passwords, login codes) and the private places where Bloom reads nothing.
- `passages.py` keeps the most useful sentences of a long text within the budget, with a gap
  mark where text was left out. It never rewrites the text.
- `memory.py` keeps, in a local SQLite file, the action chosen with its app, site, page
  fingerprint and kind of text, and, when allowed, a short redacted excerpt of a drafted reply.
  Summaries and translations restate the screen, so their text is never kept.
  It gives back the user's preferences, their habits and the previous result on the same page.
- `local.py` asks the local model two questions under a 0.4 s deadline: the kind of text, and
  whether it reveals something intimate about a particular person. Without an answer in time,
  the run goes on with the rules alone.
- `decision/adapters/systemone.py` calls Ollama's `/v1/systemone` decision API on loopback,
  after checking that the model is local and has the decision capability. The default model is
  `laya:322m-multilingual-bf16` (Apache 2.0, 658 MB). `BLOOM_SYSTEM1_MODEL=` disables it.
- Block B only reports the usual action. `app.py` puts it first in the pie menu (`habit_first`).
- The bridge adds a `memory` command and view (D's bridge, not `core/contracts.py`), shown as a
  Memory page: turn memory off, write preferences, list private places, forget one or all entries.

## Rationale

- Nothing leaves the machine and no dependency is added (`sqlite3` is in the standard library,
  `aiohttp` was already used by the Ollama generator).
- The model is reached only through an adapter in `decision/adapters/`, so block B stays without
  network or SDK, and import-linter still enforces it.
- Extractive selection keeps the block's rule: it sorts and cuts, it does not summarize with an LLM.
- Every model answer is optional. A slow, missing or remote model changes nothing but the labels.

## Accepted consequences

- **The small model is weak at these tasks.** On the frozen situations its kind label is right
  31.9 % of the time, and it flags intimate texts with low precision (see `lab/results/2026-12-22_context-block/`).
  It is therefore used only where a mistake is cheap: an extra hint for the ranker, and keeping
  no excerpt when it is unsure. It adds nothing to the habits on the blind set.
- **A habit can be wrong.** In a place with a clear habit, the usual action comes first even when the
  text calls for another one (0 of 12 on the blind set). The menu keeps its size, so its last
  suggestion can drop out; every action stays available in the main window.
- **Some browser pages are refused.** Without the browser connector a page has no address, so once
  the user has listed a private website, such pages are not read at all.
- **Personal data on disk.** The memory file (`.bloom/memory.sqlite3` next to the audit) is
  created user-only (0600), with `secure_delete`, at most 200 entries and 30 days. Secrets are
  redacted before writing, but rule-based detection misses some (75 % recall on a blind set).
  The user can turn it off, inspect it and forget everything from the Memory page.
- **Memory and download.** Laya adds 658 MB of weights. The project launcher keeps one model
  loaded, so Laya and the writing model take turns; Laya is warmed up in the background after
  each run. Tested with Ollama 0.40.6; the project runtime 0.40.24 is not yet tested with Laya.
- **Files outside block B:** `app.py` (wiring), one adapter in A's folder, D's bridge and shell
  (Memory page). Their owners must review them.
