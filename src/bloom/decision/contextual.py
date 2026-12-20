"""Fast, transparent heuristic ranking for the two live assistants."""

import re

from bloom.core.contracts import ActionDescriptor, ActionPlan, Candidate, ContextBundle, ResolvedAction


class ContextualRanker:
    async def rank(self, bundle: ContextBundle, actions: list[ActionDescriptor]) -> ActionPlan:
        text = " ".join(f.content for f in bundle.fragments).lower()
        message = bool(re.search(r"\b(mail|gmail|outlook|bonjour|hello|dear|cordialement|regards)\b", text))
        meeting = bool(re.search(r"\b(réunion|meeting|rendez-vous|invitation)\b", text))
        order = (
            ["calendar.add_event", "reply.draft", "text.summarize"]
            if meeting
            else ["reply.draft", "text.summarize", "notes.save"]
            if message
            else ["text.summarize", "study.sheet", "study.quiz"]
        )
        weights = {a.id: (10 - order.index(a.id) if a.id in order else 1) for a in actions}
        total = sum(weights.values())
        return ActionPlan(
            request_id=bundle.request_id,
            decided_by="context-rules-v1",
            latency_ms=0,
            candidates=[
                Candidate(action_id=a.id, label=a.label, prob=weights[a.id] / total)
                for a in sorted(actions, key=lambda a: -weights[a.id])[:3]
            ],
        )

    async def assess(self, bundle: ContextBundle, action: ResolvedAction) -> None:
        return None
