"""Real block B: labels what is on screen, trims it to the budget, and remembers what was done.

No network here. The small decision model is injected by app.py through `DecisionPort`; it only
answers two easy questions (what kind of text is this? is it intimate?). Without it, or when it is
too slow, everything still works: the text is simply not labeled.
"""

from __future__ import annotations

import asyncio
import re
import sqlite3
from typing import NamedTuple
from uuid import uuid4

from bloom.context.memory import Memory, Recall
from bloom.context.passages import select
from bloom.context.privacy import exclusion, find_secrets
from bloom.core.contracts import (
    ContextBundle,
    DecisionPort,
    Fragment,
    Observation,
    Question,
    RunState,
    RunStatus,
    Sensitivity,
    Trust,
)
from bloom.core.policy import allowed_backends

# What the model chooses from -> the label given to the other blocks. The live menu rules look for
# the words "mail" and "meeting": a label lets them recognize a text that never says them.
KINDS = {
    "a mail, a chat message or a comment written to me": "mail or chat message",
    "an event, an appointment or a deadline with a date or a time": "meeting or appointment",
    "a lesson, an article or a documentation page to read": "course or article",
    "source code, logs or terminal output": "source code",
    "something else: a shop, a form, a menu, a list of links": "",
}
# Asked as a topic: on our own examples, this small model never answered yes to "is it intimate?".
INTIMATE = (
    "a particular person's illness, pregnancy, therapy or body",
    "a particular person's love life or sexual orientation",
    "a particular person's faith or political opinions",
    "a particular person's debts, court case or criminal record",
)
KIND_QUESTION = Question(id="kind", kind="choice", prompt="What is this text?", choices=list(KINDS))
INTIMATE_QUESTION = Question(
    id="intimate",
    kind="choice",
    prompt="Which of these does the text reveal?",
    choices=[
        *INTIMATE,
        "general knowledge, news or facts about no one in particular",
        "an ordinary everyday or work message",
    ],
)
GIVEN_ON_PURPOSE = {"user.input", "local.document"}  # typed or chosen by the user, not captured
SAMPLE = 1200  # bytes: small decision models read about 1,000 tokens, question included
# Only a reply is the user's own new text. Summaries, sheets, explanations and translations
# restate the screen, and the captured text is never kept.
OWN_WRITING = {"reply.draft"}
BROWSER = re.compile(r"firefox|chrom|brave|vivaldi|epiphany|safari|\bedge\b|\bopera\b|^browser$", re.I)

Source = tuple[str, str | None, Trust]


class Seen(NamedTuple):
    """The current screen, kept between `assemble` and `remember`."""

    obs: Observation
    kind: str = ""
    intimate: bool | None = None  # None: nobody answered
    usual: str = ""  # the action this user takes in such a case


def _size(text: str | None) -> int:
    # One budget unit per UTF-8 byte: deliberately conservative, not a tokenizer claim.
    return len((text or "").encode("utf-8"))


def for_writing(bundle: ContextBundle, instruction: str) -> tuple[ContextBundle, str]:
    """What a text generator needs: the user's preferences belong to the task, not to the source data
    it must never obey, and the habits only help to choose an action.
    """
    wishes = " ".join(f.content for f in bundle.fragments if f.source == "prefs" and f.trust is Trust.USER)
    kept = [f for f in bundle.fragments if f.source != "prefs" and not f.source.startswith("ltm:")]
    if wishes:
        instruction += (
            "\nThe user's own preferences for tone, language and signature, to follow only where this task "
            f"leaves the choice, never for facts or for the output format: {wishes}"
        )
    return bundle.model_copy(update={"fragments": kept}), instruction


class LocalContext:
    def __init__(
        self,
        memory: Memory | None = None,
        model: DecisionPort | None = None,
        *,
        floor: Sensitivity = Sensitivity.LOCAL_ONLY,
        deadline_s: float = 0.4,
    ) -> None:
        self.memory, self.model, self.floor, self.deadline_s = memory, model, floor, deadline_s
        self.seen: Seen | None = None

    # ── Before the menu ──

    def blocked(self, obs: Observation) -> str | None:
        """The app or site that Bloom must not read, if this is one. app.py asks right after the
        capture, before the text is shown, saved or sent to a model."""
        if obs.app_bundle_id in GIVEN_ON_PURPOSE:
            return None
        try:
            rules = self.memory.excluded if self.memory else []
        except (sqlite3.Error, OSError):
            return "any app until its list of private places can be read again"
        if found := exclusion(obs.app_bundle_id, obs.url, rules, obs.window_title):
            return found
        # Captured through accessibility, a browser page comes without its address, so a private
        # website cannot be recognized: once the user has listed one, such a page is not read.
        if obs.url is None and BROWSER.search(obs.app_bundle_id) and any("." in rule for rule in rules):
            return "a browser page whose address is unknown while private websites are listed"
        return None

    async def assemble(self, obs: Observation, budget_tokens: int) -> ContextBundle:
        if self.blocked(obs):
            obs = obs.model_copy(update={"window_title": None, "selected_text": None, "url": None})
        kind, intimate = await self._read(obs)
        recall = self._recall(obs, kind)
        self.seen = Seen(obs, kind, intimate, recall.usual)

        budget = max(0, budget_tokens)
        spare = budget - _size(obs.selected_text)
        # Served first, so that a long text cannot evict where it comes from: without the title and
        # the URL, a long email is no longer recognized as one. A tenth of the budget is guaranteed
        # to the origin, a fifth to origin and memory together, plus whatever a short text leaves.
        origin, origin_cut = self._fit(
            [
                ("device.app", obs.app_bundle_id, Trust.SYSTEM),
                ("device.kind", kind, Trust.SYSTEM),
                ("device.window", obs.window_title, Trust.UNTRUSTED),
                ("device.url", obs.url, Trust.UNTRUSTED),
            ],
            max(budget // 10, spare),
        )
        own, own_cut = self._fit(
            [
                ("prefs", recall.preferences, Trust.USER),
                ("ltm:habits", recall.habits, Trust.SYSTEM),
                # Written by a model from third-party content: it may carry an injection.
                ("stm", recall.page, Trust.UNTRUSTED),
            ],
            max(budget // 5, spare) - sum(f.cost_tokens for f in origin),
        )
        left = budget - sum(f.cost_tokens for f in [*origin, *own])
        text = obs.selected_text or ""
        selection, _ = self._fit([("device.selection", select(text, left), Trust.UNTRUSTED)], left)
        kept = selection[0].content if selection else ""
        return ContextBundle(
            request_id=uuid4(),
            fragments=[*selection, *origin, *own],
            budget_tokens=budget_tokens,
            dropped=[*(["device.selection"] if kept != text else []), *origin_cut, *own_cut],
        )

    def _fit(self, sources: list[Source], budget: int) -> tuple[list[Fragment], list[str]]:
        """Label the sources in order until the budget is spent. Also returns the names of those cut."""
        fragments: list[Fragment] = []
        dropped: list[str] = []
        budget = max(0, budget)
        for source, raw, trust in sources:
            if not raw:
                continue
            content = raw.encode("utf-8")[:budget].decode("utf-8", errors="ignore")
            if content:
                cost = _size(content)
                fragments.append(
                    Fragment(
                        content=content,
                        source=source,
                        sensitivity=self._sensitivity(source, content),
                        trust=trust,
                        cost_tokens=cost,
                    )
                )
                budget -= cost
            if content != raw:
                dropped.append(source)
        return fragments, dropped

    def _sensitivity(self, source: str, content: str) -> Sensitivity:
        """The floor, raised for the memory and for any text that contains a secret. Never lowered."""
        if self.floor < Sensitivity.LOCAL_ONLY and (
            not source.startswith("device.") or find_secrets(content)
        ):
            return Sensitivity.LOCAL_ONLY
        return self.floor

    async def _read(self, obs: Observation) -> tuple[str, bool | None]:
        """Ask the small model what the text is. No answer in time means no label, never a failure."""
        if self.model is None or not (obs.selected_text or "").strip():
            return "", None
        title, text = (obs.window_title or "")[:200], obs.selected_text or ""
        read = select(text, SAMPLE)  # the sentences the generator is most likely to use
        fragments, _ = self._fit(
            [
                ("device.window", title, Trust.UNTRUSTED),
                ("device.selection", read, Trust.UNTRUSTED),
            ],
            4 * (SAMPLE + 200),
        )
        sample = ContextBundle(request_id=uuid4(), fragments=fragments, budget_tokens=4 * (SAMPLE + 200))
        if not allowed_backends(sample, [self.model]):
            return "", None
        try:
            async with asyncio.timeout(self.deadline_s):
                kind, intimate = await asyncio.gather(
                    self.model.decide(sample, KIND_QUESTION), self.model.decide(sample, INTIMATE_QUESTION)
                )
        except Exception:  # not installed, busy, too slow: the run goes on without a label
            return "", None
        label = KINDS.get(kind.choice or "", "") if kind.confidence >= 0.5 else ""
        # An unsure "nothing intimate", or one about a text the model did not read in full, does not
        # clear a text.
        private = intimate.choice in INTIMATE
        sure = intimate.confidence >= 0.6 and read == text
        return label, True if private else False if sure else None

    def _recall(self, obs: Observation, kind: str) -> Recall:
        try:
            return self.memory.recall(obs, kind) if self.memory else Recall()
        except (sqlite3.Error, OSError):
            return Recall()  # a damaged memory must not prevent a run

    # ── After the run ──

    def remember(self, run: RunState) -> None:
        """Called by app.py once the run is over. Only actions that were carried out are kept."""
        seen = self.seen
        if (
            self.memory is None
            or seen is None
            or run.trigger.id != seen.obs.trigger_id
            or run.status is not RunStatus.DONE
            or run.chosen is None
        ):
            return
        own = run.chosen.generated_by and run.chosen.action_id in OWN_WRITING
        text = run.chosen.args.get("text") if own else None
        # Without a clear "no, nothing intimate" from the model we were given, no text is kept.
        cleared = self.model is None or seen.intimate is False
        prose = isinstance(text, str) and not text.lstrip().startswith("{")  # a quiz is JSON
        self.memory.remember(
            seen.obs,
            action_id=run.chosen.action_id,
            kind=seen.kind,
            excerpt=str(text) if cleared and prose else "",
            private=bool(seen.intimate),
        )
