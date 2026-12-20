"""Task-specific output contracts and checks for short, source-grounded reading results."""

from __future__ import annotations

import re
import unicodedata
from hashlib import sha256

from pydantic import BaseModel, Field, model_validator

from bloom.core.contracts import ContextBundle, Fragment, Generator, Sensitivity, Trust
from bloom.surface.prompts import quiz_instruction, selection_instruction


def normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def words(text: str) -> list[str]:
    return re.findall(r"[\wÀ-ÿ]+(?:['\u2019][\wÀ-ÿ]+)?", text)


def french(text: str) -> bool:
    if re.search(r"\b(bonjour|cordialement|merci|réunion)\b", text.lower()):
        return True
    return len(re.findall(r"\b(le|la|les|des|une|est|dans|pour|qui|sur|du|de|et)\b", text.lower())) >= 3


class QuizItem(BaseModel):
    question: str = Field(min_length=8, max_length=350)
    options: list[str] = Field(min_length=4, max_length=4)
    answer: int = Field(ge=0, le=3)
    explanation: str = Field(min_length=8, max_length=500)
    evidence: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def meaningful_options(self) -> QuizItem:
        cleaned = [normalized(option) for option in self.options]
        if len(set(cleaned)) != 4 or any(
            len(option) < 2 or re.fullmatch(r"[a-d][.)]?", option) for option in cleaned
        ):
            raise ValueError("Quiz answers must contain four distinct actual answers, not A/B/C/D.")
        if any(len(option) > 250 for option in self.options):
            raise ValueError("Quiz answers must be concise.")
        return self


class Quiz(BaseModel):
    warning: str | None = None
    questions: list[QuizItem] = Field(min_length=1, max_length=4)


class MaskedItem(BaseModel):
    sentence_index: int = Field(ge=0)
    answer_text: str = Field(min_length=2, max_length=100)
    wrong_1: str = Field(min_length=2, max_length=250)
    wrong_2: str = Field(min_length=2, max_length=250)
    wrong_3: str = Field(min_length=2, max_length=250)


class MaskedQuiz(BaseModel):
    questions: list[MaskedItem] = Field(min_length=1, max_length=3)


async def prepare_quiz(generator: Generator, bundle: ContextBundle, source: str) -> str:
    sentences, indexed_bundle = indexed_source(bundle, source)
    instruction = quiz_instruction("French" if french(source) else "the source language")
    feedback = ""
    questions: list[QuizItem] = []
    for _ in range(2):
        raw = await generator.generate(indexed_bundle, instruction + feedback)
        try:
            masked = MaskedQuiz.model_validate_json(raw)
        except ValueError:
            feedback = (
                "\nREPAIR: return valid JSON with existing sentence_index, exact answer_text "
                "and all three concrete wrong_1, wrong_2 and wrong_3 fields for each question."
            )
            continue
        for item in masked.questions:
            try:
                if item.sentence_index >= len(sentences):
                    raise ValueError("Choose an existing sentence_index.")
                evidence = sentences[item.sentence_index]
                match = re.search(re.escape(item.answer_text.strip()), evidence, re.IGNORECASE)
                if not match or len(words(item.answer_text)) > 8:
                    raise ValueError(
                        "Copy answer_text EXACTLY from the selected sentence, without adding words."
                    )
                options = [option.strip() for option in [item.wrong_1, item.wrong_2, item.wrong_3]]
                position = sha256(evidence.encode()).digest()[0] % 4
                options.insert(position, evidence[match.start() : match.end()])
                gap = evidence[: match.start()] + "[…]" + evidence[match.end() :]
                question = (
                    "Complète selon le texte : " if french(source) else "Complete according to the source: "
                ) + gap
                prepared = QuizItem(
                    question=question,
                    options=options,
                    answer=position,
                    explanation=(
                        "Le passage donne la réponse." if french(source) else "The passage states the answer."
                    ),
                    evidence=evidence,
                )
                if all(normalized(q.question) != normalized(prepared.question) for q in questions):
                    questions.append(prepared)
            except ValueError as exc:
                feedback = f"\nCorrection: {str(exc)[:180]} Use another source concept."
        if len(questions) >= 2:
            return Quiz(questions=questions[:2]).model_dump_json()
        feedback += (
            "\nREPAIR: provide two distinct supported questions if possible; otherwise keep one valid "
            "question. Do not invent content to fill a quota or copy a placeholder."
        )
    if questions:
        warning = (
            "Une seule question a pu être vérifiée pour ce passage."
            if french(source)
            else "Only one question could be verified for this passage."
        )
        return Quiz(questions=questions[:1], warning=warning).model_dump_json()
    raise RuntimeError("The local model could not prepare a valid source-based quiz. Try another passage.")


class ExtractSelection(BaseModel):
    indices: list[int] = Field(min_length=1, max_length=3)


def indexed_source(bundle: ContextBundle, source: str) -> tuple[list[str], ContextBundle]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", source) if len(words(s)) >= 3]
    sentences = list({normalized(sentence): sentence for sentence in sentences}.values())
    while (
        sentences
        and len("\n".join(f"{i}: {s}" for i, s in enumerate(sentences)).encode()) > bundle.budget_tokens
    ):
        sentences.pop()
    if not sentences:
        raise ValueError("Select a readable passage with complete sentences.")
    indexed = "\n".join(f"{i}: {s}" for i, s in enumerate(sentences))
    selection_bundle = bundle.model_copy(
        update={
            "fragments": [
                Fragment(
                    content=indexed,
                    source="device.selection",
                    sensitivity=Sensitivity.LOCAL_ONLY,
                    trust=Trust.UNTRUSTED,
                    cost_tokens=len(indexed.encode()),
                )
            ]
        }
    )
    return sentences, selection_bundle


async def select_excerpts(generator: Generator, bundle: ContextBundle, action: str, source: str) -> str:
    """The model selects important sentences; displayed facts stay verbatim from the source."""
    sentences, selection_bundle = indexed_source(bundle, source)
    instruction = selection_instruction(
        action,
        max(1, min(80, int(len(words(source)) * 0.6)))
        if action == "text.summarize"
        else 140
        if action == "study.explain"
        else 180,
    )
    feedback = ""
    for _ in range(2):
        try:
            selected = ExtractSelection.model_validate_json(
                await generator.generate(selection_bundle, instruction + feedback)
            )
            if any(i < 0 or i >= len(sentences) for i in selected.indices):
                raise ValueError("Select only existing sentence numbers.")
            indices = list(dict.fromkeys(selected.indices))
            salient = [
                i
                for i, sentence in enumerate(sentences)
                if re.search(
                    r"souligne que|n'a pas encore|pas encore|therefore|not yet|en conclusion|donc",
                    sentence,
                    re.IGNORECASE,
                )
            ]
            if action == "text.summarize":
                limit = max(1, min(80, int(len(words(source)) * 0.6)))
                # Keep the subject and explicit conclusions/uncertainties in short extracts.
                # These remain verbatim facts, including their original attribution.
                indices = list(dict.fromkeys([0, *salient, *indices]))
                chosen: list[int] = []
                for i in indices:
                    if len(chosen) < 2 and len(words(" ".join(sentences[j] for j in [*chosen, i]))) <= limit:
                        chosen.append(i)
                if not chosen:
                    raise ValueError("Choose a shorter essential sentence.")
                return " ".join(sentences[i] for i in sorted(chosen))
            indices = sorted(list(dict.fromkeys([0, *salient, *indices, *range(len(sentences))]))[:3])
            limit = 140 if action == "study.explain" else 180
            kept: list[int] = []
            for index in indices:
                if len(words(" ".join(sentences[j] for j in [*kept, index]))) <= limit:
                    kept.append(index)
            if not kept:
                raise ValueError("Select a shorter passage with concise sentences.")
            if action == "study.explain":
                titles = (
                    ["Le sujet", "Un point pour comprendre", "Ce qu'il faut retenir"]
                    if french(source)
                    else ["The subject", "A point to understand", "An important nuance"]
                )
            else:
                titles = (
                    ["Idée centrale", "Développement", "À retenir"]
                    if french(source)
                    else ["Central point", "Reasoning", "Takeaway"]
                )
            return "\n\n".join(f"## {titles[i]}\n{sentences[index]}" for i, index in enumerate(kept))
        except ValueError as exc:
            feedback = f"\nCorrection required: {exc} Return valid JSON with existing indices only."
    raise RuntimeError("The local model could not select suitable source passages. Try a shorter selection.")


async def prepare_reading(generator: Generator, bundle: ContextBundle, action: str, source: str) -> str:
    """Prepare bounded source-grounded reading results, with at most one repair attempt."""
    if action in {"text.summarize", "study.sheet", "study.explain"}:
        return await select_excerpts(generator, bundle, action, source)
    if action == "study.quiz":
        return await prepare_quiz(generator, bundle, source)
    raise ValueError("Unknown reading action.")
