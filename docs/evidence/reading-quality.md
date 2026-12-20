# Reading quality and execution windows

Date: 2026-12-19. Follow-up to real user feedback. See ADR 0013 and PROGRESS.md.

## Failures reproduced and corrected

The initial checks established transport/completion but were insufficient to establish useful
content. Actual user feedback exposed letter-only quiz answers, verbose explanations mistaken
for summaries, repeated definition lists, and inaccurate statements. Actual local-model probes
also found actor reversals and incorrect paraphrases. A 3B comparison did not solve fidelity
and, while overlapping another loaded model and compilation, exhausted host RAM/swap.
Kernel logs confirmed a global OOM on December 18 at 22:01 Europe/Paris, killing VS Code.

The default remains qwen2.5:1.5b. The abandoned 3B evaluation weights were removed.

- Summaries select source excerpts, at most two sentences, at most 80 words and 60% of the
  source word count. Subject and explicit conclusion/uncertainty cues are preserved.
- Revision sheets group up to three actual source passages under connected headings.
- Explanations use guided source readings rather than unverified generated paraphrases.
  They preserve actors, attribution and explicit pending decisions using actual text.
- Quiz questions mask an actual source concept. Correct answers come directly from that
  sentence, and three distinct substantive wrong options complete the choices. Explicit
  wrong_1/wrong_2/wrong_3 fields corrected a small-model counting failure with arrays.
- A maximum of one repair attempt is used. Verified partial quizzes disclose their reduced
  count; malformed/placeholder answers are never presented as a valid new quiz.
- Old invalid quiz history is identified in the UI. Safe formatting renders headings, lists,
  bold and inline code; raw HTML and image requests are not executed.

## Actual content review

[The twelve reviewed outputs](../../lab/results/2026-12-19_reading-quality/results.json)
include source text, result, duration, format checks and limited content gates. They combine
nine final summary/sheet/quiz outputs and three subsequent final guided readings. Failed
exploratory attempts are not counted as successes. This is a small functional review on three
synthetic French passages, not a benchmark of model accuracy or pedagogical effectiveness.

- Gaming passage: the summary has 30 words and keeps exploration/Hallownest and the balance
  between exploration and combat. The sheet links subject, movement unlocks and takeaway.
  The final quiz disclosed one verified question; its answer is an actual source phrase.
- Fictional attributed news: summary, sheet and guided reading preserve that the judge has
  not yet decided. They do not invent an ideological classification or turn an attributed
  administrative position into a judicial ruling. Two cloze questions have source-backed answers.
- Science: the source describes photosynthesis. The summary/sheet retain the process and
  energy role; the two verified quiz answers include photosynthesis and oxygen. Guided
  reading remains concise. No external biological facts are introduced by the excerpt modes.

All twelve final outputs passed the explicit format/content gates and were read against the
source. Distractors can still be grammatically weak; questions are basic cloze exercises.
Excerpts may omit useful details and do not provide fluent synthesis or outside definitions.
The user's exact original articles were not available: these fixtures are representative tests.

## Actual interface and native lifecycle

The default nine browser regressions pass. Separate live tests verify actual edited note
creation, safe formatting, Activity reopening, saved context, closing/recovering a question
and explicit cancellation. The opt-in actual-model UI test passes: a short French draft,
approval/file display and a quiz with four non-placeholder answers and interactive correction.

The actual Tauri/WebKit check passes using the newly compiled executable. It verifies:

- Dedicated window approval, actual file and formatted result.
- Native close and Activity recreation, including the original captured context.
- Follow-up action on the same context without returning to the main window.
- Recovering a closed pending question through the native trigger event, without starting
  a new run; cancellation leaves exactly one completed note and one cancelled reply.
- Opening additional views keeps three execution windows and preserves the active question.

WebDriver's own close command closes only a WebKit view; it is not a valid simulation of
closing a Tauri host. The final check uses native closure, the same operation as Escape.

## Resource checks

Inference is isolated in a user systemd scope with a 2 GiB hard cap, 128 MiB swap cap,
one model/request, reduced batch/context and immediate unloading after requests. The direct
content checks peaked at 1,678,716,928 bytes (about 1.56 GiB), with zero swap at the final sample;
/api/ps confirmed zero loaded models after generation. The final UI model check peaked at
1,650,434,048 bytes, with about 1.4 MiB swap. The final UI rerun with per-request RAM admission also passed, peaking at 1,465,925,632 bytes
with zero final swap and zero OOM events (see model-memory.json in the same results folder).
The model service was stopped after validation.

[The complete native-check memory report](../../lab/results/2026-12-19_reading-quality/native-memory.json)
records a 799,719,424-byte peak (about 763 MiB) below its 1,100 MiB test-scope ceiling, with
zero OOM events. That scope includes the driver, Python bridge, Vite and the native views;
it is not a steady-state product measurement. Native builds used one job in a separate
1,800 MiB scope. No native compilation overlapped the final inference checks.

These observations establish bounded resource use for the tested paths. A long-running
soak test on larger histories and more desktop configurations remains future work.

## Follow-up: normal use on a low-memory desktop

The user reported every action being rejected by the fixed available-memory threshold.
Remove that admission check both from generation and model startup. Earlier measurements
above remain historical evidence; admission is no longer part of the current implementation.
Runtime consumption limits, one model/request and immediate unloading are retained. New
regression tests submit an actual local HTTP test request and simulate launcher execution
with 512 MiB available, without starting a real model or running a native build.
