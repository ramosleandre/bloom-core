"""Real local actions. Generation is prepared before approval; writes only happen in execute."""

from __future__ import annotations

import json
import os
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from bloom.core.contracts import (
    ActionDescriptor,
    ActionResult,
    ContextBundle,
    Criticality,
    Generator,
    Observation,
    ResolvedAction,
    Trigger,
)
from bloom.surface.prompts import EVENT_INSTRUCTION, reply_instruction, translation_instruction
from bloom.surface.reading import Quiz, french, prepare_reading

CATALOG = [
    ActionDescriptor(
        id="reply.draft", label="Draft a reply", floor=Criticality.REVERSIBLE, needs_generation=True
    ),
    ActionDescriptor(id="calendar.add_event", label="Prepare a calendar event", floor=Criticality.REVERSIBLE),
    ActionDescriptor(id="text.summarize", label="Summarize", floor=Criticality.SAFE, needs_generation=True),
    ActionDescriptor(id="text.translate", label="Translate", floor=Criticality.SAFE, needs_generation=True),
    ActionDescriptor(id="notes.save", label="Save a note", floor=Criticality.REVERSIBLE),
    ActionDescriptor(
        id="study.explain", label="Explain this passage", floor=Criticality.SAFE, needs_generation=True
    ),
    ActionDescriptor(
        id="study.sheet", label="Create a revision sheet", floor=Criticality.SAFE, needs_generation=True
    ),
    ActionDescriptor(id="study.quiz", label="Quiz me", floor=Criticality.SAFE, needs_generation=True),
]


Ask = Callable[[str, list[str]], Awaitable[str]]


def ics_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("\r", "")
        .replace("\n", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def event_file(title: str, start: datetime, end: datetime) -> str:
    if start.tzinfo is None or end.tzinfo is None or end <= start:
        raise ValueError("Provide start/end times with a UTC offset, and an end after the start.")
    from datetime import UTC

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Bloom//Local Assistant//EN",
        "BEGIN:VEVENT",
        f"UID:{uuid4()}@bloom.local",
        f"DTSTAMP:{datetime.now(UTC):%Y%m%dT%H%M%SZ}",
        f"DTSTART:{start.astimezone(UTC):%Y%m%dT%H%M%SZ}",
        f"DTEND:{end.astimezone(UTC):%Y%m%dT%H%M%SZ}",
        f"SUMMARY:{ics_escape(title)}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    # Fold by UTF-8 bytes without breaking a codepoint.
    folded = []
    for line in lines:
        chunks: list[str] = []
        current = ""
        for char in line:
            if len((current + char).encode()) > 70:
                chunks.append(current)
                current = char
            else:
                current += char
        chunks.append(current)
        folded.append("\r\n ".join(chunks))
    return "\r\n".join(folded) + "\r\n"


class LocalSurface:
    def __init__(self, observation: Observation, generator: Generator, ask: Ask, output: Path) -> None:
        self.observation, self.generator, self.ask, self.output = observation, generator, ask, output

    async def observe(self, trigger: Trigger) -> Observation:
        return self.observation.model_copy(update={"trigger_id": trigger.id})

    def available(self, obs: Observation) -> list[ActionDescriptor]:
        return list(CATALOG)

    async def resolve(self, action_id: str, bundle: ContextBundle) -> ResolvedAction:
        if action_id not in {a.id for a in CATALOG}:
            raise ValueError("Unknown action.")
        text = next((f.content for f in bundle.fragments if f.source == "device.selection"), "")
        if not text.strip():
            raise ValueError("No readable context was captured.")
        if action_id == "notes.save":
            content = self.observation.selected_text or text
        elif action_id == "calendar.add_event":
            instruction = EVENT_INSTRUCTION
            try:
                fields = json.loads(await self.generator.generate(bundle, instruction))
                if not isinstance(fields, dict):
                    fields = {}
            except (ValueError, RuntimeError):
                fields = {}
            title = fields.get("title")
            if not isinstance(title, str) or not title.strip():
                title = await self.ask("Event title", [])
            dates = []
            for field in ("start", "end"):
                value = fields.get(field)
                try:
                    parsed = datetime.fromisoformat(value) if isinstance(value, str) else None
                except ValueError:
                    parsed = None
                if parsed is None or parsed.tzinfo is None:
                    value = await self.ask(
                        f"Confirm the {field} date/time with UTC offset (example: 2027-01-12T14:00+01:00)", []
                    )
                    parsed = datetime.fromisoformat(value)
                dates.append(parsed)
            content = event_file(title, dates[0], dates[1])
        elif action_id in {"text.summarize", "study.explain", "study.sheet", "study.quiz"}:
            content = await prepare_reading(self.generator, bundle, action_id, text)
        else:
            instruction = ""
            if action_id == "reply.draft":
                intent = await self.ask(
                    "What should the reply say?", ["Accept", "Decline", "Ask for more information"]
                )
                instruction = reply_instruction(intent, "French" if french(text) else "the source language")
            elif action_id == "text.translate":
                language = await self.ask("Translate into which language?", ["French", "English"])
                instruction = translation_instruction(language)
            content = await self.generator.generate(bundle, instruction)
            if action_id == "study.quiz":
                content = Quiz.model_validate_json(content).model_dump_json()
        return ResolvedAction(
            action_id=action_id,
            args={"text": content},
            preview=content,
            generated_by=self.generator.model_id
            if action_id not in {"notes.save", "calendar.add_event"}
            else None,
        )

    async def execute(self, action: ResolvedAction) -> ActionResult:
        if action.action_id not in {a.id for a in CATALOG} or set(action.args) != {"text"}:
            raise ValueError("Invalid action arguments.")
        text = action.args["text"]
        if not isinstance(text, str) or not text.strip() or len(text) > 200000:
            raise ValueError("Action text must be nonempty and bounded.")
        if action.action_id == "study.quiz":
            text = Quiz.model_validate_json(text).model_dump_json()
        path = None
        if action.action_id in {"notes.save", "reply.draft", "calendar.add_event"}:
            self.output.mkdir(parents=True, exist_ok=True)
            suffix = ".ics" if action.action_id == "calendar.add_event" else ".md"
            target = self.output / f"{action.action_id}-{uuid4().hex[:12]}{suffix}"
            descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
                    stream.write(text)
            except BaseException:
                target.unlink(missing_ok=True)
                raise
            path = str(target.resolve())
        return ActionResult(
            ok=True,
            detail=json.dumps(
                {
                    "format": "bloom-result-v1",
                    "text": text,
                    "path": path,
                    "kind": "quiz" if action.action_id == "study.quiz" else "text",
                    "model": action.generated_by,
                    "grounding": "guided-source"
                    if action.action_id == "study.explain"
                    else "source-excerpts"
                    if action.action_id in {"text.summarize", "study.sheet", "study.explain"}
                    else None,
                },
                ensure_ascii=False,
            ),
        )
