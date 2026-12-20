# Source-grounded reading review

Date: 2026-12-19. Local model: qwen2.5:1.5b, CPU inference.

results.json contains twelve actual reviewed outputs on synthetic French passages.
The final implementation uses excerpts/guided readings and source-derived cloze questions.
Outputs were consolidated from the final reading review and a subsequent guided-reading run;
failed exploratory responses are excluded, not relabeled. One gaming quiz discloses one
verified question; the other two quizzes have two. This set is not an accuracy benchmark.

model-memory.json records the final model-scope memory and OOM counters.

native-memory.json covers the complete isolated Tauri/WebKit lifecycle test, not only app RAM.

Reproduce actual generation, without concurrent native builds:

```bash
make model-serve  # separate terminal; bounded Linux runtime
uv run python lab/reading/quality.py
```

Review all results against their source; automated gates alone do not establish relevance.
See docs/evidence/reading-quality.md for findings, resource limits and remaining limitations.
