"""Choose which sentences of a long text fit in the budget. Sorts and cuts: nothing is rewritten.

Keeping the first bytes of a long text loses the request at the end of a mail thread or the result
at the end of a report. Here every sentence gets a score, the best ones are kept in their original
order, and each gap is marked with "[…]" on its own line.
"""

from __future__ import annotations

import re
from collections import Counter
from math import log

GAP = "[…]"
SENTENCE = re.compile(r"[^\n]+?(?:[.!?…]+[\"'\u00bb\u201d)]*(?=\s)|(?=\n)|\Z)")
PROSE = re.compile(r"(?:\w\S*\s+){3}.*[.!?…][\"'\u00bb\u201d)]*$")
WORD = re.compile(r"[^\W\d_]{4,}")

# What the reader must do or answer comes first, then what decides, defines, limits or concludes.
REQUESTS = re.compile(
    r"\?|\b(?:please|could you|can you|need(?:s|ed)?|must|required?|deadline|due|no later than"
    r"|by (?:mon|tues|wednes|thurs|fri)day|merci de|peux-tu|pouvez-vous|pourri(?:ez|ons)|il faut"
    r"|doi(?:t|s|vent)|devr\w+|date limite|avant le|au plus tard|jusqu['\u2019]au)\b",
    re.IGNORECASE,
)
CUES = re.compile(
    r"\b(?:decided|decision|agreed|approved|confirm\w*|result\w*|show(?:s|ed)|found|therefore|however"
    r"|because|except|unless|only if|not yet|means|is called|defined|in conclusion|important\w*|should"
    r"|d[eé]cid\w+|d[eé]cision|valid\w+|r[eé]sultat\w*|montre\w*|donc|cependant|toutefois|car|sauf"
    r"|[aà] condition|pas encore|signifie|on appelle|d[eé]fini\w*|en conclusion)\b",
    re.IGNORECASE,
)
FACTS = re.compile(r"\d")
BOILERPLATE = re.compile(
    r"cookie|unsubscribe|se d[eé]sabonner|all rights reserved|tous droits r[eé]serv[eé]s|privacy policy"
    r"|politique de confidentialit[eé]|sent from my|envoy[eé] de mon|newsletter|©|mentions l[eé]gales",
    re.IGNORECASE,
)


def _size(text: str) -> int:
    return len(text.encode("utf-8"))


def _cut(text: str, budget: int) -> str:
    return text.encode("utf-8")[: max(0, budget)].decode("utf-8", errors="ignore")


def _score(sentence: str, weights: dict[str, float], position: float) -> float:
    words = [w.lower() for w in WORD.findall(sentence)]
    if len(sentence.split()) < 4 or not words:
        return 0.0  # menus, names, isolated headings
    central = sum(weights[w] for w in words) / len(words)
    score = central + (position < 0.05 or position > 0.9) / 4 + bool(FACTS.search(sentence)) / 4
    score += 2 if REQUESTS.search(sentence) else 1 if CUES.search(sentence) else 0
    return score * (0.2 if BOILERPLATE.search(sentence) else 1.0)


def select(text: str, budget: int) -> str:
    """The text itself when it fits, otherwise its most useful sentences within `budget` bytes."""
    if _size(text) <= budget:
        return text
    spans = [m.span() for m in SENTENCE.finditer(text) if m.group().strip()]
    if sum(1 for span in spans if PROSE.search(text[slice(*span)])) < 6:
        return _cut(text, budget)  # code, logs or a table: a hole would make it wrong

    counts = Counter(w.lower() for w in WORD.findall(text))
    top = log(1 + max(counts.values(), default=1))
    weights = {w: log(1 + n) / top for w, n in counts.items()}
    seen: set[str] = set()
    ranked: list[tuple[float, int]] = []
    for i, (start, end) in enumerate(spans):
        sentence = text[start:end].strip()
        repeated = sentence.lower() in seen
        seen.add(sentence.lower())
        ranked.append((0.0 if repeated else _score(sentence, weights, i / len(spans)), i))
    first = next((i for score, i in ranked if score), 0)

    mark = _size(GAP) + 2
    ranked.sort(key=lambda item: (item[1] != first, -item[0], item[1]))
    kept: set[int] = set()
    chosen = ""
    for _ in range(2):  # the first pass books a gap mark per sentence, the second uses what is left
        used = _size(chosen) or mark
        for score, i in ranked:
            cost = _size(text[slice(*spans[i])]) + mark
            if score > 0 and i not in kept and used + cost <= budget:
                kept.add(i)
                used += cost
        chosen = _join(text, spans, sorted(kept))
    return chosen if kept else _cut(text, budget)


def _join(text: str, spans: list[tuple[int, int]], kept: list[int]) -> str:
    """The kept sentences with their original spacing, and a mark wherever something is missing."""
    parts: list[str] = []
    following = 0
    for i in kept:
        if i != following:
            parts.append(f"\n{GAP}\n" if parts else f"{GAP}\n")
        elif parts:
            parts.append(text[spans[i - 1][1] : spans[i][0]][:2])  # at most an empty line
        parts.append(text[slice(*spans[i])])
        following = i + 1
    return "".join(parts) + (f"\n{GAP}" if following < len(spans) else "")
