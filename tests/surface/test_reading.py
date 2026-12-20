import json
from uuid import uuid4

import pytest

from bloom.core.contracts import ContextBundle, Sensitivity
from bloom.surface.reading import Quiz, prepare_reading

SOURCE = (
    "Les racines absorbent l'eau du sol. La chlorophylle capte la lumière. "
    "Le glucose fournit de l'énergie à la plante."
)


class Replies:
    model_id = "test-only"
    max_sensitivity = Sensitivity.LOCAL_ONLY

    def __init__(self, replies):
        self.replies = iter(replies)
        self.calls = []

    async def generate(self, bundle, instruction):
        self.calls.append(instruction)
        return json.dumps(next(self.replies))


def bundle():
    return ContextBundle(request_id=uuid4(), fragments=[], budget_tokens=4000)


def question(options=None):
    return {
        "question": "Que captent les plantes grâce à la chlorophylle ?",
        "options": options or ["la lumière", "le vent", "le sable", "la chaleur"],
        "answer": 0,
        "explanation": "La chlorophylle capte la lumière selon le texte.",
        "evidence": "La chlorophylle capte la lumière.",
    }


@pytest.mark.parametrize(
    "options",
    [["A", "B", "C", "D"], ["A.", "B.", "C.", "D."], ["la lumière"] * 4, ["", "one", "two", "three"]],
)
def test_quiz_rejects_placeholders_and_duplicates(options):
    with pytest.raises(ValueError):
        Quiz.model_validate({"questions": [question(options)]})


async def test_quiz_repairs_letter_placeholders_into_real_supported_answers():
    valid = {
        "sentence_index": 1,
        "answer_text": "la lumière",
        "wrong_1": "le vent",
        "wrong_2": "le sable",
        "wrong_3": "la chaleur",
    }
    invalid = {**valid, "wrong_1": "A", "wrong_2": "B", "wrong_3": "C"}
    generator = Replies([{"questions": [invalid]}, {"questions": [valid]}])
    value = json.loads(await prepare_reading(generator, bundle(), "study.quiz", SOURCE))
    item = value["questions"][0]
    assert item["options"][item["answer"]] == "la lumière"
    assert "[…]" in item["question"]
    assert len(generator.calls) == 2


async def test_quiz_rejects_correct_answer_not_supported_by_its_quote():
    wrong = {
        "sentence_index": 1,
        "answer_text": "le sable",
        "wrong_1": "le vent",
        "wrong_2": "la chaleur",
        "wrong_3": "les oiseaux",
    }
    with pytest.raises(RuntimeError, match="valid source-based quiz"):
        await prepare_reading(Replies([{"questions": [wrong]}] * 2), bundle(), "study.quiz", SOURCE)


async def test_summary_is_short_and_requires_actual_source_evidence():
    good = {"indices": [1]}
    bad = {"indices": [999]}
    text = await prepare_reading(Replies([bad, good]), bundle(), "text.summarize", SOURCE)
    assert text.endswith("La chlorophylle capte la lumière.")
    assert text in SOURCE
    assert "##" not in text


async def test_quiz_keeps_only_verified_questions_and_discloses_partial_result():
    valid = {
        "sentence_index": 1,
        "answer_text": "la lumière",
        "wrong_1": "le vent",
        "wrong_2": "le sable",
        "wrong_3": "la chaleur",
    }
    invalid = {**valid, "answer_text": "an invented concept"}
    value = json.loads(
        await prepare_reading(
            Replies([{"questions": [valid, invalid]}, {"questions": [invalid]}]),
            bundle(),
            "study.quiz",
            SOURCE,
        )
    )
    assert len(value["questions"]) == 1
    assert value["warning"]
    question = value["questions"][0]
    assert question["options"][question["answer"]] in question["evidence"]


async def test_explanation_preserves_an_explicit_pending_decision():
    source = "Le parti saisit le juge. Le juge n'a pas encore rendu sa décision."
    result = await prepare_reading(Replies([{"indices": [0, 1]}]), bundle(), "study.explain", source)
    assert "pas encore" in result
    assert "rendu sa décision." in result
    assert "Le sujet" in result


async def test_guided_reading_removes_repeated_source_sentences():
    source = SOURCE + " " + SOURCE
    result = await prepare_reading(Replies([{"indices": [0, 1, 2]}]), bundle(), "study.explain", source)
    assert result.count("La chlorophylle capte la lumière.") == 1
    assert result.count("## ") <= 3
