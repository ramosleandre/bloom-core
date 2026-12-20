# Prompt instruction development checks

Synthetic development cases on the existing local qwen2.5:1.5b model. These files record
prompt iterations, including rejected results. They are not a new relevance benchmark,
training dataset or evidence of a general accuracy gain.

| File | Meaning |
|---|---|
| baseline-instructions.json | Actual task/system wording recorded before edits, without inference |
| baseline-reading.json | Before edits: science summary and quiz |
| after-instructions.json | Intermediate task/system wording, before final draft/calendar refinements |
| after-reading.json | Initial task-specific wording, four reading modes |
| initial-quiz-instruction.txt | Initial quiz instruction before clarifying the role of distractors |
| after-quiz-refined.json | Intermediate quiz check after the distractor clarification |
| after-direct-tasks.json | Initial direct-task outputs; includes unsupported commitments and date errors |
| rejected-task-last-instructions.json | Experimental task-last wording snapshot, rejected |
| rejected-task-last-reading.json | Task-last quiz failed both attempts; other modes only passed structural gates |
| rejected-task-last-direct-tasks.json | Experimental direct outputs, not retained request ordering |
| final-instructions.json | Retained task/system wording and request order |
| final-reading.json | Retained prompts, four reading modes; inspect raw model attempts and final rendering |
| final-direct-tasks.json | Retained direct-task outputs; synthetic clarifications are recorded separately |
| memory.json | Existing service limits, cumulative counters and unloaded-model check after inference |

Reading checks can be repeated from the repository root, with the existing bounded model
service running and without native compilation:

```bash
uv run python lab/reading/quality.py --case science \
  --action text.summarize study.sheet study.explain study.quiz \
  --out .bloom/prompt-reading-check.json
make check
```

The script's PASS and `quality_pass` fields only mean its explicit gates passed: verbatim
sentences, bounded length, populated options and copied correct answers. They do not prove
good concept coverage or plausible grammatical distractors. Read the actual output.

Interpretation and known failures: [instruction evidence](../../../docs/evidence/prompt-instructions.md).

Manual final review: the summary remains unchanged and reading modes omit the glucose
mechanism. Quiz alternatives remain weak. The refusal still invents availability, translation
loses a name's accent, and explicit event extraction misses the end time. Weekday-only dates
correctly trigger clarification in the retained sample. Structural PASS does not override
these findings; no general relevance gain is claimed.
