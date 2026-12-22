"""A private place is refused right after the capture: its text reaches neither the shell nor a file."""

from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest

from bloom.app import live, memory_path
from bloom.context.memory import Memory
from bloom.core.contracts import Observation
from bloom.interface.bridge import ShellBridge, StartCommand


async def test_a_private_site_is_refused_before_its_text_is_shown_or_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BLOOM_AUDIT_PATH", str(tmp_path / "audit.jsonl"))
    monkeypatch.setenv("BLOOM_OUTPUT_DIR", str(tmp_path / "notes"))
    monkeypatch.setenv("BLOOM_SYSTEM1_MODEL", "")
    Memory(memory_path()).excluded = ["https://www.mybank.example/login"]

    async def capture(trigger_id: UUID) -> tuple[Observation, str]:
        page = Observation(
            trigger_id=trigger_id,
            app_bundle_id="browser",
            window_title="Accounts",
            selected_text="SECRET-TEXT",
            url="https://secure.mybank.example/accounts",
            captured_at=datetime.now(UTC),
        )
        return page, "Browser extension"

    monkeypatch.setattr("bloom.surface.capture.capture", capture)
    bridge = ShellBridge(lambda ui: live(bridge, ui), tmp_path / "audit.jsonl", live=True)
    await bridge.command(StartCommand(type="start", action_id="notes.save"))
    assert bridge.task is not None
    await bridge.task
    result = bridge.state.history[0]
    assert result.status == "failed"
    assert "Bloom does not read mybank.example" in (result.error or "")
    assert bridge.state.observation is None and bridge.state.executions[0].observation is None
    assert holding(tmp_path, b"SECRET-TEXT") == []


def holding(folder: Path, text: bytes) -> list[Path]:
    return [path for path in folder.rglob("*") if path.is_file() and text in path.read_bytes()]
