# Model instructions

Task-specific wording lives in [surface/prompts.py](../src/bloom/surface/prompts.py).
The common system instruction remains in
[decision/adapters/ollama.py](../src/bloom/decision/adapters/ollama.py).
This separation keeps C's task definitions inside C and A's provider safeguards inside A.
No block imports another block; the core contracts are unchanged.

## Current expectations

| Task | Model instruction | Existing output contract |
|---|---|---|
| Summary | Select the central point and useful supporting facts, with a short word budget; omit secondary detail | JSON indices of 1–2 source sentences |
| Revision sheet | Select complementary concepts, relationships and consequences instead of an unrelated glossary | JSON indices of 2–3 source sentences |
| Guided reading | Select subject, explanatory mechanism and nuance supported by the passage | JSON indices of 2–3 source sentences |
| Quiz | Important cloze concepts, exact source answers, same-type grammatical distractors, no invented extra question to fill a quota | questions with sentence_index, answer_text and wrong_1/wrong_2/wrong_3 |
| Reply draft | Follow the explicit intention and source tone; address the request directly without invented commitments | Plain message body, at most 90 words |
| Translation | Preserve meaning, register, names, numbers, negations, uncertainty and paragraphs; exclude source labels/metadata | Plain translated passage |
| Calendar | Extract only supported title and explicit date-times/UTC offsets; missing or ambiguous fields are null | JSON title/start/end |
| Note | No generation | Preserve captured text and save only after approval |

The system instruction identifies device.selection as the actual passage, treats source text
as untrusted data, preserves facts/attribution/uncertainty and requests only the task output.
It forbids invented commitments and claims that an action was already sent or saved.
The request keeps separate TASK and SOURCE DATA labels, with the task first as before.
These labels and the system wording are guidance, not an enforcement boundary against
instructions embedded in source text. A task-last experiment failed the quiz check and
was not retained.
Quiz distractors are explicitly identified as intentionally incorrect choices; they may name
other concepts absent from the source, but are not additional factual claims about it.
Calendar instructions require complete dates and explicit offsets; weekdays alone are
insufficient. They request preserving supplied offsets rather than converting clock times.

## Editing and validation

Keep instructions focused on the requested action. Source wording determines reading output
language; reply and quiz instructions specify French when the current detector recognizes it,
otherwise the passage language. Translation uses the user's requested language. JSON keys
remain English regardless of output language.

Retain the `Return ONLY JSON` marker for structured tasks: the existing adapter uses it to
enable JSON mode. Do not change field names or ask for free-form teaching paragraphs while
the consumer expects sentence indices. Do not request more words, questions or retries than
the existing validators and renderers permit. Those are implementation changes, not prompt edits.

Run `make check` after modifications. Small actual-model checks must run one request at a
time inside the existing bounded model service, without concurrent native compilation.
Inspect raw responses as well as the displayed result; the lab's structural PASS is not a
semantic relevance score. Model failures and weak distractors remain reportable outcomes.

## Limits of the instruction-only increment

The selected model, decoding options, 4,000-byte source budget, 3,072-token context window,
output validators, one-repair limit, approvals and UI are unchanged. No fine-tuning or
automatic learning occurs. No available-RAM admission threshold was introduced.

Reading results still use source excerpts. The renderer still prioritizes the first sentence
and explicit conclusion/uncertainty markers, limits summaries to two sentences/80 words/60%
of source words, and supplies fixed headings for sheets/guided readings. It can therefore
override a useful model selection. Better instructions alone cannot remove those constraints,
produce a genuine explanatory reformulation or guarantee plausible distractors.

Recorded checks and observed limits:
[prompt instruction evidence](evidence/prompt-instructions.md).
