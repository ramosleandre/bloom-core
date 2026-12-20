# Model instruction checks (2026-12-19)

## Scope

The user requested better instructions, before changing the model or building a new
evaluation dataset. Task wording is now centralized in surface/prompts.py. The Ollama
system instruction distinguishes the passage from application/title/URL metadata and
requests faithful, concise task output. Task instructions describe the purpose of each
reading mode, quiz distractor quality, reply intent, translation fidelity and missing event
details. Existing JSON fields, validators, renderers, inference options and approvals remain.
Note saving still does not invoke the model. No UI or core contract changes were made here.

Raw synthetic inputs, model replies and displayed outputs are in
`lab/results/2026-12-19_prompt-instructions/`. No personal browsing text was used.

## Method and limitations

- Baseline: the existing science passage, summary and quiz, before editing instructions.
- Retained instructions: the same passage for summary, sheet, guided reading and quiz.
- Direct-task checks: a short meeting invitation, translation and explicit/ambiguous event
  sources. resolve() prepares results only; execute() was not called. Clarification replies
  are synthetic test inputs recorded separately from model output.
- qwen2.5:1.5b, unchanged decoding/context/output budgets. Each request ran sequentially in
  the existing capped model service, without native compilation or a second model.
- The existing lab's format/content gates are limited structural checks. Its `quality_pass`
  name does not establish pedagogical value, useful coverage or overall relevance. Raw
  replies were read alongside the source and final rendering.

This small development check is not an unbiased benchmark or evidence of a general accuracy
gain. It also exposed failures that previous format-only checks would not have identified.

## Observations

The final reading run passed the existing structural gates in all four modes, with one
model attempt each:

| Mode | Final output | Manual interpretation |
|---|---|---|
| Summary | 22 words, unchanged from baseline | Concise and source-faithful, incomplete mechanism |
| Revision sheet | 32 words under fixed headings | Correct excerpts, omits the transformation into glucose |
| Guided reading | 37 words including headings | Same substantive excerpts; not an explanatory reformulation |
| Quiz | Two cloze questions with source-derived correct answers | Concrete options, but weak type/grammar consistency |

The baseline summary is 22 words and remains unchanged by the new instructions. It states
where photosynthesis occurs and that light enables organic matter production, but omits
the water/carbon-dioxide-to-glucose mechanism. The raw model can select that mechanism;
the unchanged renderer prioritizes the first sentence and explicit conclusion before those
selections. This also limits the sheet and guided reading. Changing prompts cannot undo it.

Quiz outputs can contain actual source-supported answers while offering poor distractors:
processes are mixed with organs, and alternatives do not always fit the same grammatical
gap. Explicit guidance to keep alternatives of the same type and include necessary articles
did not establish a reliable semantic improvement. These weaknesses are not labelled solved.

An attempted change to put the task after the source was rejected. The quiz returned English
paraphrases instead of copied French answer phrases, then omitted mandatory fields on repair.
Both attempts failed validation on a previously working passage. The original task-first
request ordering was restored. The rejected outputs are retained with `rejected-task-last-`
filenames; they are not outputs of the retained implementation.

Direct-task trials also exposed unsupported availability in a refusal, modification of a
person's name in translation, and unreliable calendar extraction. One initial extraction
changed +01:00 to Z without changing the clock time; another invented a date for a weekday.
Calendar wording was tightened to require explicit complete dates and offsets. Model output
must still be checked: syntactically valid date-times need not be faithful to the source.
Drafts and calendar files retain the existing preview and approval flow.

Final retained direct-task outputs were reviewed separately:

| Case | Observed output | Assessment |
|---|---|---|
| Refuse meeting and ask for another time | Refusal followed by invented availability tomorrow at 09:00 | Fails intent/fidelity despite the explicit instruction; remains open |
| Translate a launch-status message | Preserves negation, pending approval and Karim; renders Léa as Lea | Mostly faithful, but exact proper-name preservation is not reliable |
| Explicit event | Correct 2027-01-12 14:00+01:00 start, null end despite an explicit 15:00 end | Offset error absent in this sample; unnecessary end-time clarification remains |
| Weekday-only event | Both dates null, title partly in English | Dates correctly requested via clarification in this sample; title language remains weak |

The calendar previews' final times include the supplied test clarification answers. They
are not evidence that the model extracted those missing fields correctly. None of these
previews was saved or sent by the development check.

## Validation and resources

Two controlled adapter tests preserve actual task/source transmission, JSON mode and
keep_alive=0. They do not assert that a model obeys natural-language instructions.
Full Python checks are recorded in PROGRESS.md. Frontend/native code was unchanged by this
increment and no new native build or UI validation is claimed here.

The existing model scope retained MemoryMax=2 GiB and MemorySwapMax=128 MiB. Its cumulative
MemoryPeak was 1,678,950,400 bytes and cumulative OOM/kill counters were zero; this peak
includes earlier work and is not a phase-specific measurement. After the final requests,
/api/ps returned an empty model list. No extra weights or available-RAM admission threshold
were introduced. The user's existing model service was left running idle.

## Remaining work

Prompt instructions now state the intended behavior more precisely and are editable in one
place. They do not enforce semantic correctness. Important next steps are to agree examples
of acceptable results on real user passages, review the excerpt-prioritization heuristic,
and validate distractors, names, commitments and source-supported event dates. Those changes
were deliberately left outside this instruction-only increment.

Final retained-output details, validation and resource counters are indexed in the raw
directory's README. Retained failures must be reported alongside successful format checks.
