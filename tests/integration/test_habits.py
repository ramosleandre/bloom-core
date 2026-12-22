"""The composition puts the usual action first without changing the menu's size."""

from uuid import uuid4

from bloom.app import habit_first
from bloom.core.contracts import ActionDescriptor, ActionPlan, Candidate, Criticality

CATALOG = [
    ActionDescriptor(id=name, label=name.upper(), floor=Criticality.SAFE)
    for name in ("text.summarize", "study.sheet", "study.quiz", "text.translate")
]
PLAN = ActionPlan(
    request_id=uuid4(),
    candidates=[
        Candidate(action_id=a.id, label=a.label, prob=p)
        for a, p in zip(CATALOG[:3], (0.5, 0.3, 0.2), strict=True)
    ],
    decided_by="rules",
    latency_ms=0,
)


def order(plan: ActionPlan) -> list[str]:
    return [c.action_id for c in plan.candidates]


def test_the_usual_action_comes_first_and_the_last_one_leaves() -> None:
    plan = habit_first(PLAN, CATALOG, "text.translate")
    assert order(plan) == ["text.translate", "text.summarize", "study.sheet"]
    assert plan.candidates[0].label == "TEXT.TRANSLATE" and plan.candidates[0].prob == 0.5
    assert plan.decided_by == "rules+habits"


def test_an_action_already_shown_moves_up() -> None:
    assert order(habit_first(PLAN, CATALOG, "study.quiz")) == ["study.quiz", "text.summarize", "study.sheet"]


def test_nothing_changes_without_a_known_habit() -> None:
    for usual in ("", "text.summarize", "mail.fly"):
        assert habit_first(PLAN, CATALOG, usual) == PLAN
