# Context block: passages, secrets, habits and a small local model

Date: 2026-12-22. Commit: 680c70c. Machine: Windows 11 laptop, i7-13700HX, 24 GB, RTX 5060; Bloom
in WSL2, Ollama 0.40.6 on Windows, reached through a small relay. Model:
laya:322m-multilingual-bf16. Not the reference Mac: compare the scores, not the times.

```bash
uv run python lab/context/bench.py --model laya:322m-multilingual-bf16 --out lab/results/2026-12-22_context-block
```

All texts are synthetic. `_dev` sets served to change the rules; `_blind` sets were written by an
author who could not see the code, after the rules were committed. The model answered all 3,640
questions of this run. An earlier run lost 164 answers in the relay and was discarded.

| What | Simplest alternative | Block B |
|---|---|---|
| must-read sentences kept in 4,000 bytes (20 long texts) | 47.7 % (beginning only) | 73.3 % |
| same, in 2,000 bytes | 24.4 % | 46.5 % |
| secrets found, blind set, first measurement (c0483b0) | none | 75.0 %, precision 91.8 % |
| top 1 / top 3 of the live menu, 72 situations | 18.1 % / 31.9 % (no label) | 27.8 % / 50.0 % (label from the model) |
| top 1 with the user's history, blind set of 48 | 16.7 % (empty memory) | 54.2 % (rules only, and with the model) |
| intimate texts recognized, blind set of 100 | none | 60.0 %, precision 30.8 % (model) |

## What it says

- **Passages** are the clearest gain, without any model, in about 6 ms.
- **Memory** adds 37.5 points of top 1, but look at the groups. Where the user follows a habit it is
  right 24 times out of 24; in a place never seen it changes nothing (16.7 %); and where the
  situation should win over the habit it is never right (0 of 12; without memory, 2 with the rules
  alone and 4 with the model's label). The
  total depends on the share of each group, half of the lines being habits: it is not a
  prediction for real use.
- **The model** names the right kind of text 31.9 % of the time; always answering the most common
  kind would give 25 %. The label still
  helps the live ranker. It adds nothing to the habits on the blind set.
- **Intimate texts**: two out of five are missed and most alerts are false. This is why only
  drafted replies keep an excerpt, and never when the model is unsure.
- **Secrets**: one out of four was missed. After this measurement, rules for two card brands were
  added (78.3 % and 92.2 % in results.json), which is no longer a blind figure.

The live menu's top 3 stays below the 7 out of 10 asked by the roadmap (v0.2), with or without label.
