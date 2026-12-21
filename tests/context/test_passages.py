"""A long text keeps its useful sentences, in order, within the budget."""

from __future__ import annotations

import random

import pytest

from bloom.context.passages import GAP, select

FILLER = [
    f"Paragraph {i} describes how the {noun} of the building were painted during that summer."
    for i, noun in enumerate(["walls", "doors", "windows", "stairs", "gates", "roofs", "fences"] * 12)
]


def test_a_text_that_fits_is_returned_unchanged() -> None:
    text = "One line.\n\n  Another   one, with its own spaces.\t"
    assert select(text, len(text.encode())) == text


@pytest.mark.parametrize("position", [3, 40, 82])
def test_a_request_is_kept_wherever_it_is(position: int) -> None:
    request = "Could you please confirm the budget before Friday 14 May?"
    text = " ".join([*FILLER[:position], request, *FILLER[position:]])
    kept = select(text, 1500)
    assert request in kept
    assert kept.startswith(FILLER[0])  # the opening says what the text is about
    assert len(kept.encode()) <= 1500


def test_kept_sentences_are_verbatim_in_order_and_gaps_are_marked() -> None:
    text = "\n".join(FILLER)
    kept = [line for line in select(text, 1500).split("\n") if line != GAP]
    positions = [text.index(line) for line in kept]
    assert positions == sorted(positions)
    assert GAP in select(text, 1500).split("\n")


def test_menus_repeated_lines_and_cookie_banners_do_not_take_the_room() -> None:
    menu = "Home\nProducts\nContact\nWe use cookies to improve your experience on this website.\n"
    text = menu * 30 + "\n".join(FILLER)
    kept = select(text, 1500)
    assert "Products" not in kept
    assert kept.count("cookies") <= 1


def test_code_is_cut_at_the_end_rather_than_pierced() -> None:
    code = "\n".join(f"    value_{i} = compute(previous_{i}, step={i})" for i in range(200))
    assert select(code, 1000) == code[:1000]


def test_the_budget_holds_on_any_text() -> None:
    pick = random.Random(7)  # noqa: S311 -- test data
    pieces = [
        "Hello there my friend.",
        "é€😀",
        "\n",
        " ",
        "…",
        "Is it?",
        "1234",
        "a" * 300,
        "Fin !",
        "\r\n",
        "»",
    ]
    for _ in range(400):
        text = "".join(pick.choice(pieces) for _ in range(pick.randrange(1, 120)))
        budget = pick.choice([-1, 0, 1, 5, 17, 60, 300, 2000])
        kept = select(text, budget)
        assert kept == text or len(kept.encode()) <= max(0, budget)
