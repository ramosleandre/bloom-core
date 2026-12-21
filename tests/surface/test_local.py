import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from uuid import uuid4

import pytest

from bloom.context.local import LocalContext
from bloom.core.contracts import ContextBundle, Observation, Sensitivity, Trigger
from bloom.core.pipeline import handle_trigger
from bloom.decision.contextual import ContextualRanker
from bloom.interface.mock import MockInterface
from bloom.surface.local import LocalSurface, event_file


class MemoryAudit:
    def __init__(self):
        self.runs = []

    def record(self, run):
        self.runs.append(run)


class Generator:
    model_id = "test-only"
    max_sensitivity = Sensitivity.LOCAL_ONLY

    async def generate(self, bundle: ContextBundle, instruction: str) -> str:
        if "Return ONLY JSON" in instruction:
            import json

            source = bundle.fragments[0].content
            if '"indices"' in instruction:
                return json.dumps({"indices": [0]})
            return json.dumps(
                {
                    "sections": [
                        {"heading": "Summary", "text": "Prepared from the source.", "evidence": source}
                    ]
                }
            )
        return "Prepared from the source."


async def ask(prompt: str, options: list[str]) -> str:
    return options[0] if options else "Requested clarification"


def observation(text: str = "Bonjour, peux-tu confirmer notre réunion ?") -> Observation:
    return Observation(
        trigger_id=uuid4(), app_bundle_id="firefox", selected_text=text, captured_at=datetime.now(UTC)
    )


async def test_context_is_local_untrusted_and_within_budget() -> None:
    bundle = await LocalContext().assemble(observation("é" * 1000), 100)
    assert bundle.max_sensitivity is Sensitivity.LOCAL_ONLY and bundle.has_untrusted
    assert sum(f.cost_tokens for f in bundle.fragments) <= 100
    assert "device.selection" in bundle.dropped
    assert bundle.fragments[0].content == "é" * 46  # the app name, "firefox", keeps its 7 bytes


@pytest.mark.parametrize("verdict", ["approve", "reject"])
async def test_note_pipeline_writes_only_after_approval(
    tmp_path: Path, verdict: Literal["approve", "reject"]
) -> None:
    audit = MemoryAudit()
    surface = LocalSurface(observation(), Generator(), ask, tmp_path)
    run = await handle_trigger(
        Trigger(kind="hotkey", at=datetime.now(UTC)),
        surface=surface,
        context=LocalContext(),
        ranker=ContextualRanker(),
        interface=MockInterface(pick="notes.save", verdict=verdict),
        audit=audit,
    )
    assert run.status == ("done" if verdict == "approve" else "cancelled")
    files = await asyncio.to_thread(lambda: list(tmp_path.glob("*.md")))
    assert len(files) == (1 if verdict == "approve" else 0)
    if files:
        assert "Bonjour" in await asyncio.to_thread(files[0].read_text)
    assert audit.runs == [run]


async def test_generation_returns_real_content_without_files(tmp_path: Path) -> None:
    obs = observation(
        "This source contains factual text. Another sentence provides enough detail for a short test summary."
    )
    surface = LocalSurface(obs, Generator(), ask, tmp_path)
    bundle = await LocalContext().assemble(obs, 4000)
    prepared = await surface.resolve("text.summarize", bundle)
    result = await surface.execute(prepared)
    assert "This source contains factual text" in result.detail
    assert not await asyncio.to_thread(lambda: list(tmp_path.iterdir()))


def test_calendar_is_utc_escaped_and_folded() -> None:
    start = datetime(2027, 1, 12, 14, tzinfo=UTC)
    value = event_file("Title, with; new\nline " + "é" * 100, start, start + timedelta(hours=1))
    assert "DTSTART:20270112T140000Z" in value
    assert "Title\\, with\\; new\\nline" in value
    assert all(len(line.encode()) <= 75 for line in value.split("\r\n"))
    with pytest.raises(ValueError):
        event_file("bad", start, start)


async def test_wrong_and_expired_approval_never_writes(tmp_path: Path) -> None:
    from bloom.core.contracts import ApprovalResponse

    class WrongInterface(MockInterface):
        async def ask_approval(self, req):
            return ApprovalResponse(run_id=uuid4(), verdict="approve")

    run = await handle_trigger(
        Trigger(kind="hotkey", at=datetime.now(UTC)),
        surface=LocalSurface(observation(), Generator(), ask, tmp_path),
        context=LocalContext(),
        ranker=ContextualRanker(),
        interface=WrongInterface(pick="notes.save"),
        audit=MemoryAudit(),
    )
    assert run.status == "cancelled"
    assert not await asyncio.to_thread(lambda: list(tmp_path.iterdir()))


async def test_saving_a_long_note_preserves_text_beyond_model_budget(tmp_path: Path) -> None:
    text = "Long local note. " * 1000
    obs = observation(text)
    surface = LocalSurface(obs, Generator(), ask, tmp_path)
    bundle = await LocalContext().assemble(obs, 4000)
    prepared = await surface.resolve("notes.save", bundle)
    assert prepared.preview == text
    result = await surface.execute(prepared)
    import json

    saved = Path(json.loads(result.detail)["path"])
    assert await asyncio.to_thread(saved.read_text) == text


async def test_failed_execution_is_failed_in_the_core(tmp_path: Path) -> None:
    from bloom.core.contracts import ActionResult

    class FailedSurface(LocalSurface):
        async def execute(self, action):
            return ActionResult(ok=False, detail="The output directory is not writable.")

    run = await handle_trigger(
        Trigger(kind="hotkey", at=datetime.now(UTC)),
        surface=FailedSurface(observation(), Generator(), ask, tmp_path),
        context=LocalContext(),
        ranker=ContextualRanker(),
        interface=MockInterface(pick="notes.save"),
        audit=MemoryAudit(),
    )
    assert run.status == "failed"
    assert run.error == "The output directory is not writable."
