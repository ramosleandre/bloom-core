from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

from bloom.app import live
from bloom.core.contracts import Interface
from bloom.interface.bridge import ShellBridge


async def receive(socket, phase):
    while True:
        message = await socket.receive_json(timeout=3)
        assert message["type"] == "state", message
        if message["state"]["phase"] == phase:
            return message["state"]


async def test_real_note_over_websocket_and_edited_approval(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BLOOM_OUTPUT_DIR", str(tmp_path / "notes"))
    monkeypatch.setenv("BLOOM_AUDIT_PATH", str(tmp_path / "audit.jsonl"))

    async def run(interface: Interface):
        return await live(bridge, interface)

    bridge = ShellBridge(run, tmp_path / "audit.jsonl", live=True)
    async with TestClient(TestServer(bridge.application(tmp_path))) as client:
        assert isinstance(client.server.port, int)
        bridge.port = client.server.port
        socket = await client.ws_connect("/api/ws", origin=f"http://127.0.0.1:{bridge.port}")
        await socket.send_json({"type": "authenticate", "token": bridge.token})
        assert (await socket.receive_json())["state"]["mode"] == "live"
        await socket.send_json({"type": "start", "text": "A real note.", "action_id": "notes.save"})
        approval = await receive(socket, "approval")
        assert not (tmp_path / "notes").exists()
        await socket.send_json(
            {
                "type": "approval",
                "response": {
                    "run_id": approval["approval"]["run_id"],
                    "verdict": "edit",
                    "edited_args": {"text": "Edited real note."},
                },
            }
        )
        state = await receive(socket, "idle")
        assert state["history"][0]["status"] == "done"
        assert next((tmp_path / "notes").glob("*.md")).read_text() == "Edited real note."
        saved = state["executions"][0]
        assert saved["observation"]["selected_text"] == "A real note."
        assert saved["run_id"] == state["history"][0]["run_id"]
        assert saved["request"]["action_id"] == "notes.save"
        assert saved["request"]["text"] is None  # Context is stored once in the observation.
        restored = ShellBridge(run, tmp_path / "audit.jsonl", live=True)
        assert str(restored.state.executions[0].execution_id) == saved["execution_id"]
        assert restored.state.executions[0].observation is not None
        assert restored.state.executions[0].observation.selected_text == "A real note."
        assert restored.state.executions[0].request is not None
        assert restored.state.executions[0].request.action_id == "notes.save"
        assert ((tmp_path / "audit.executions.json").stat().st_mode & 0o777) == 0o600
        await socket.close()


async def test_cancel_during_clarification_stops_without_writes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BLOOM_AUDIT_PATH", str(tmp_path / "audit.jsonl"))

    async def run(interface):
        return await live(bridge, interface)

    bridge = ShellBridge(run, tmp_path / "audit.jsonl", live=True)
    async with TestClient(TestServer(bridge.application(tmp_path))) as client:
        assert isinstance(client.server.port, int)
        bridge.port = client.server.port
        socket = await client.ws_connect("/api/ws", origin=f"http://127.0.0.1:{bridge.port}")
        await socket.send_json({"type": "authenticate", "token": bridge.token})
        await socket.receive_json()
        await socket.send_json(
            {"type": "start", "text": "Bonjour, réunion mardi.", "action_id": "reply.draft"}
        )
        await receive(socket, "question")
        await socket.send_json({"type": "cancel"})
        state = await receive(socket, "idle")
        assert state["history"][0]["status"] == "cancelled"
        assert state["history"][0]["result"] is None
        await socket.close()


async def test_missing_file_is_a_failed_audited_run(tmp_path: Path, monkeypatch) -> None:
    from bloom.interface.bridge import StartCommand

    monkeypatch.setenv("BLOOM_AUDIT_PATH", str(tmp_path / "audit.jsonl"))
    bridge = ShellBridge(lambda ui: live(bridge, ui), tmp_path / "audit.jsonl", live=True)
    request = StartCommand(type="start", file_path=str(tmp_path / "missing.pdf"))
    await bridge.command(request)
    assert bridge.task is not None
    await bridge.task
    result = bridge.state.history[0]
    assert result.status == "failed"
    assert "FileNotFoundError" in (result.error or "")
    assert (tmp_path / "audit.jsonl").is_file()
    assert bridge.state.executions[0].request == request
    assert bridge.state.executions[0].observation is None
    restored = ShellBridge(lambda ui: live(bridge, ui), tmp_path / "audit.jsonl", live=True)
    assert restored.state.executions[0].request == request


async def test_old_execution_cannot_cancel_current_question(tmp_path):
    from uuid import uuid4

    import pytest

    from bloom.interface.bridge import CancelCommand

    bridge = ShellBridge(lambda ui: live(bridge, ui), tmp_path / "audit.jsonl", live=True)
    bridge.state = bridge.state.model_copy(update={"execution_id": uuid4()})
    with pytest.raises(ValueError, match="no longer active"):
        await bridge.command(CancelCommand(type="cancel", execution_id=uuid4()))


async def _capture_fallback_recovery(tmp_path, monkeypatch, *, provide_text):
    from datetime import UTC, datetime

    from bloom.core.contracts import Observation

    calls = []

    async def capture(trigger_id):
        calls.append(trigger_id)
        return Observation(
            trigger_id=trigger_id,
            app_bundle_id="discord" if len(calls) == 1 else "firefox",
            selected_text=None if len(calls) == 1 else "New Firefox selection.",
            captured_at=datetime.now(UTC),
        ), "Desktop accessibility"

    monkeypatch.setattr("bloom.surface.capture.capture", capture)
    monkeypatch.setenv("BLOOM_OUTPUT_DIR", str(tmp_path / "notes"))
    bridge = ShellBridge(lambda ui: live(bridge, ui), tmp_path / "audit.jsonl", live=True)
    async with TestClient(TestServer(bridge.application(tmp_path))) as client:
        assert isinstance(client.server.port, int)
        bridge.port = client.server.port
        socket = await client.ws_connect("/api/ws", origin=f"http://127.0.0.1:{bridge.port}")
        await socket.send_json({"type": "authenticate", "token": bridge.token})
        await socket.receive_json()
        await socket.send_json({"type": "start", "action_id": "notes.save"})
        question = await receive(socket, "question")
        assert "cancel this action" in question["question"]["prompt"]
        assert len(calls) == 1
        # Changing the foreground app cannot replace an unanswered request.
        await socket.send_json({"type": "start", "action_id": "notes.save"})
        error = await socket.receive_json()
        assert error["type"] == "error"
        assert "Finish or cancel" in error["message"]
        assert len(calls) == 1
        if provide_text:
            await socket.send_json(
                {
                    "type": "answer",
                    "request_id": question["question"]["request_id"],
                    "answer": "Manual context.",
                }
            )
            approval = await receive(socket, "approval")
            await socket.send_json(
                {
                    "type": "approval",
                    "response": {
                        "run_id": approval["approval"]["run_id"],
                        "verdict": "approve",
                        "edited_args": None,
                    },
                }
            )
        else:
            await socket.send_json({"type": "cancel"})
        await receive(socket, "idle")
        await socket.send_json({"type": "start", "action_id": "notes.save"})
        fresh = await receive(socket, "approval")
        assert len(calls) == 2
        assert fresh["execution_id"] != question["execution_id"]
        assert fresh["observation"]["selected_text"] == "New Firefox selection."
        assert fresh["observation"]["app_bundle_id"] == "firefox"
        await socket.send_json({"type": "cancel"})
        await receive(socket, "idle")
        await socket.close()


async def test_missing_context_question_cancel_allows_fresh_browser_capture(tmp_path, monkeypatch):
    await _capture_fallback_recovery(tmp_path, monkeypatch, provide_text=False)


async def test_manual_context_finishes_pending_request_before_fresh_capture(tmp_path, monkeypatch):
    await _capture_fallback_recovery(tmp_path, monkeypatch, provide_text=True)
