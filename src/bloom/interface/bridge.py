"""D's live Interface implementation and loopback-only shell transport.

The runner is injected by bloom.app. This module knows no other block or core implementation.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import secrets
from collections import deque
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from aiohttp import WSMsgType, web
from pydantic import Field, TypeAdapter, ValidationError

from bloom.core.contracts import (
    ActionPlan,
    ApprovalRequest,
    ApprovalResponse,
    Frozen,
    Interface,
    MenuChoice,
    Observation,
    RunState,
)


class Authenticate(Frozen):
    type: Literal["authenticate"]
    token: str


class StartCommand(Frozen):
    type: Literal["start"]
    text: str | None = Field(default=None, max_length=48000)
    file_path: str | None = Field(default=None, max_length=2000)
    action_id: str | None = None


class AnswerCommand(Frozen):
    type: Literal["answer"]
    request_id: UUID
    answer: str = Field(min_length=1, max_length=48000)


class CancelCommand(Frozen):
    type: Literal["cancel"]
    execution_id: UUID | None = None


class QuestionRequest(Frozen):
    request_id: UUID
    prompt: str
    options: list[str]


class ChoiceCommand(Frozen):
    type: Literal["choice"]
    request_id: UUID
    choice: MenuChoice


class ApprovalCommand(Frozen):
    type: Literal["approval"]
    response: ApprovalResponse


class MemoryCommand(Frozen):
    """The user changes or erases what Bloom remembers. Absent fields stay as they are."""

    type: Literal["memory"]
    enabled: bool | None = None
    preferences: str | None = Field(default=None, max_length=600)
    excluded: list[Annotated[str, Field(max_length=300)]] | None = Field(default=None, max_length=100)
    forget: Annotated[int, Field(ge=1, le=2**63 - 1)] | Literal["all"] | None = None


class MemoryEntry(Frozen):
    id: int
    at: datetime
    app: str
    site: str
    title: str
    kind: str
    action_id: str
    excerpt: str


class MemoryView(Frozen):
    enabled: bool = True
    preferences: str = ""
    excluded: list[str] = Field(default_factory=list)
    entries: list[MemoryEntry] = Field(default_factory=list)
    warning: str | None = None


ClientCommand = Annotated[
    StartCommand | ChoiceCommand | ApprovalCommand | AnswerCommand | CancelCommand | MemoryCommand,
    Field(discriminator="type"),
]
COMMAND = TypeAdapter(ClientCommand)


class ExecutionRecord(Frozen):
    execution_id: UUID
    run_id: UUID | None = None
    action_id: str | None = None
    observation: Observation | None = None
    context_source: str | None = None
    context_warning: str | None = None
    error: str | None = None
    request: StartCommand | None = None


class BridgeState(Frozen):
    phase: Literal["idle", "starting", "choice", "approval", "question", "preparing"] = "idle"
    mode: Literal["demo", "live"] = "demo"
    execution_id: UUID | None = None
    action_id: str | None = None
    executions: list[ExecutionRecord] = Field(default_factory=list)
    observation: Observation | None = None
    context_source: str | None = None
    context_warning: str | None = None
    question: QuestionRequest | None = None
    plan: ActionPlan | None = None
    approval: ApprovalRequest | None = None
    history: list[RunState] = Field(default_factory=list)
    history_warning: str | None = None
    memory: MemoryView | None = None  # None: this mode has no memory


class StateEvent(Frozen):
    type: Literal["state"] = "state"
    state: BridgeState


class ErrorEvent(Frozen):
    type: Literal["error"] = "error"
    message: str


class LiveInterface:
    """Suspend the pipeline at the two existing human interaction points."""

    def __init__(self, bridge: ShellBridge) -> None:
        self.bridge = bridge

    async def show_pie(self, plan: ActionPlan) -> MenuChoice:
        bridge = self.bridge
        if not bridge.clients:
            return MenuChoice(action_id=None, shown_at=datetime.now(UTC))
        bridge.choice = asyncio.get_running_loop().create_future()
        bridge.state = bridge.state.model_copy(update={"phase": "choice", "plan": plan})
        await bridge.broadcast()
        try:
            return await asyncio.wait_for(bridge.choice, timeout=120)
        except TimeoutError:
            return MenuChoice(action_id=None, shown_at=datetime.now(UTC))
        finally:
            bridge.choice = None

    async def ask_approval(self, req: ApprovalRequest) -> ApprovalResponse:
        bridge = self.bridge
        if not bridge.clients:
            return ApprovalResponse(run_id=req.run_id, verdict="reject")
        bridge.approval = asyncio.get_running_loop().create_future()
        bridge.state = bridge.state.model_copy(update={"phase": "approval", "approval": req})
        await bridge.broadcast()
        remaining = max(0, (req.expires_at - datetime.now(UTC)).total_seconds())
        try:
            return await asyncio.wait_for(bridge.approval, timeout=remaining)
        except TimeoutError:
            return ApprovalResponse(run_id=req.run_id, verdict="reject")
        finally:
            bridge.approval = None


class ShellBridge:
    def __init__(
        self,
        runner: Callable[[Interface], Awaitable[RunState]],
        audit_path: Path,
        *,
        port: int = 8765,
        live: bool = False,
        memory: Callable[[MemoryCommand | None], MemoryView] | None = None,
    ) -> None:
        self.runner = runner
        self.memory = memory  # injected by app.py: applies a change if any, returns the current view
        self.token = secrets.token_urlsafe(32)
        self.port = port
        self.clients: set[web.WebSocketResponse] = set()
        self.choice: asyncio.Future[MenuChoice] | None = None
        self.approval: asyncio.Future[ApprovalResponse] | None = None
        self.task: asyncio.Task[None] | None = None
        self.state = BridgeState(mode="live" if live else "demo", memory=memory(None) if memory else None)
        self.request = StartCommand(type="start")
        self.answer: asyncio.Future[str] | None = None
        self._snapshot_path = audit_path.with_suffix(".executions.json")
        self._read_history(audit_path)
        try:
            records = TypeAdapter(list[ExecutionRecord]).validate_json(self._snapshot_path.read_text())
            self.state = self.state.model_copy(update={"executions": records[:100]})
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            self.state = self.state.model_copy(
                update={"history_warning": "Some saved execution contexts could not be read."}
            )

    def _save_execution(self, run: RunState | None, error: str | None) -> None:
        if self.state.mode != "live" or self.state.execution_id is None:
            return
        record = ExecutionRecord(
            execution_id=self.state.execution_id,
            run_id=run.run_id if run else None,
            action_id=self.state.action_id,
            observation=self.state.observation,
            context_source=self.state.context_source,
            context_warning=self.state.context_warning,
            error=error,
            request=self.request.model_copy(update={"text": None})
            if self.state.observation
            else self.request,
        )
        records = [record, *self.state.executions][:100]
        self.state = self.state.model_copy(update={"executions": records})
        self._snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._snapshot_path.with_name(self._snapshot_path.name + "." + uuid4().hex + ".tmp")
        try:
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump([r.model_dump(mode="json") for r in records], stream, ensure_ascii=False)
            temporary.replace(self._snapshot_path)
        finally:
            temporary.unlink(missing_ok=True)

    def _read_history(self, path: Path) -> None:
        history: list[RunState] = []
        try:
            with path.open(encoding="utf-8") as stream:
                for line in deque(stream, maxlen=100):
                    try:
                        history.append(RunState.model_validate_json(line))
                    except ValidationError:
                        self.state = self.state.model_copy(
                            update={"history_warning": "Some unreadable activity entries were skipped."}
                        )
        except FileNotFoundError:
            pass
        except (OSError, UnicodeError):
            self.state = self.state.model_copy(
                update={"history_warning": "The saved activity log could not be read."}
            )
        self.state = self.state.model_copy(update={"history": list(reversed(history))})

    async def ask(self, prompt: str, options: list[str]) -> str:
        if not self.clients:
            raise asyncio.CancelledError
        self.answer = asyncio.get_running_loop().create_future()
        self.state = self.state.model_copy(
            update={
                "phase": "question",
                "question": QuestionRequest(
                    request_id=uuid4(),
                    prompt=prompt,
                    options=options,
                ),
            }
        )
        await self.broadcast()
        try:
            return await asyncio.wait_for(self.answer, timeout=180)
        finally:
            self.answer = None
            self.state = self.state.model_copy(update={"phase": "preparing", "question": None})
            await self.broadcast()

    async def broadcast(self) -> None:
        data = StateEvent(state=self.state).model_dump_json()
        for client in tuple(self.clients):
            with contextlib.suppress(ConnectionError, RuntimeError):
                await client.send_str(data)

    def disconnect_pending(self) -> None:
        if self.answer is not None and not self.answer.done():
            self.answer.cancel()
        if self.choice is not None and not self.choice.done():
            self.choice.set_result(MenuChoice(action_id=None, shown_at=datetime.now(UTC)))
        if self.approval is not None and not self.approval.done() and self.state.approval:
            self.approval.set_result(ApprovalResponse(run_id=self.state.approval.run_id, verdict="reject"))

    async def _run(self) -> None:
        result = None
        error = None
        try:
            result = await self.runner(LiveInterface(self))
            self.state = self.state.model_copy(update={"history": [result, *self.state.history][:100]})
        except Exception as exc:
            error = str(exc)
            # Pipeline errors normally become RunState.FAILED. An audit/startup error can still escape.
            for client in tuple(self.clients):
                with contextlib.suppress(ConnectionError, RuntimeError):
                    await client.send_str(
                        ErrorEvent(
                            message=str(exc)
                            if isinstance(exc, (ValueError, RuntimeError, OSError))
                            else "The run could not be saved or started."
                        ).model_dump_json()
                    )
        finally:
            try:
                self._save_execution(result, error)
            except OSError:
                self.state = self.state.model_copy(
                    update={"history_warning": "The result was recorded but its context could not be saved."}
                )
            self.state = self.state.model_copy(
                update={
                    "phase": "idle",
                    "plan": None,
                    "approval": None,
                    "question": None,
                    "memory": self.memory(None) if self.memory else None,
                }
            )
            await self.broadcast()

    async def command(
        self,
        command: StartCommand
        | ChoiceCommand
        | ApprovalCommand
        | AnswerCommand
        | CancelCommand
        | MemoryCommand,
    ) -> None:
        if isinstance(command, MemoryCommand):
            if self.memory is None:
                raise ValueError("The demo has no memory.")
            self.state = self.state.model_copy(update={"memory": self.memory(command)})
            await self.broadcast()
        elif isinstance(command, CancelCommand):
            if command.execution_id is not None and command.execution_id != self.state.execution_id:
                raise ValueError("This execution is no longer active.")
            if self.task is not None and not self.task.done():
                self.task.cancel()
            self.disconnect_pending()
        elif isinstance(command, AnswerCommand):
            if (
                not self.state.question
                or command.request_id != self.state.question.request_id
                or self.answer is None
                or self.answer.done()
            ):
                raise ValueError("This question is no longer active.")
            if not command.answer.strip():
                raise ValueError("Enter an answer or cancel.")
            self.answer.set_result(command.answer.strip())
        elif isinstance(command, StartCommand):
            if self.task is not None and not self.task.done():
                raise ValueError("Finish or cancel the current run before starting another.")
            self.request = command
            self.state = self.state.model_copy(
                update={
                    "phase": "starting",
                    "execution_id": uuid4(),
                    "action_id": command.action_id,
                    "plan": None,
                    "approval": None,
                    "observation": None,
                    "context_source": None,
                    "context_warning": None,
                }
            )
            self.task = asyncio.create_task(self._run())
            await self.broadcast()
        elif isinstance(command, ChoiceCommand):
            plan = self.state.plan
            if not plan or command.request_id != plan.request_id or not self.choice or self.choice.done():
                raise ValueError("This menu is no longer active.")
            if command.choice.action_id is not None and command.choice.action_id not in {
                candidate.action_id for candidate in plan.candidates
            }:
                raise ValueError("Choose an action offered by this menu.")
            shown = command.choice.shown_at
            if shown.tzinfo is None or shown > datetime.now(UTC):
                raise ValueError("The menu display time must be a past, timezone-aware timestamp.")
            self.state = self.state.model_copy(
                update={"phase": "preparing", "action_id": command.choice.action_id}
            )
            self.choice.set_result(command.choice)
            await self.broadcast()
        else:
            req = self.state.approval
            if not req or command.response.run_id != req.run_id or not self.approval or self.approval.done():
                raise ValueError("This approval is no longer active.")
            if command.response.verdict == "edit":
                edits = command.response.edited_args or {}
                if (
                    self.state.mode != "live"
                    or req.action_id == "calendar.add_event"
                    or set(edits) != {"text"}
                    or not isinstance(edits["text"], str)
                    or not 0 < len(edits["text"].strip()) <= 200000
                ):
                    raise ValueError("Only action text can be edited in live mode.")
            elif command.response.edited_args is not None:
                raise ValueError("Unexpected edited action arguments.")
            response = command.response
            if datetime.now(UTC) >= req.expires_at:
                response = ApprovalResponse(run_id=req.run_id, verdict="reject")
            self.approval.set_result(response)

    async def websocket(self, request: web.Request) -> web.WebSocketResponse:
        allowed = {
            f"http://127.0.0.1:{self.port}",
            "http://127.0.0.1:1420",
        }
        if request.headers.get("Origin") not in allowed:
            raise web.HTTPForbidden(text="Unrecognized shell origin")
        socket = web.WebSocketResponse(heartbeat=20, max_msg_size=1024 * 1024)
        await socket.prepare(request)
        try:
            message = await socket.receive(timeout=5)
            auth = Authenticate.model_validate_json(message.data) if message.type == WSMsgType.TEXT else None
            if auth is None or not secrets.compare_digest(auth.token, self.token):
                await socket.close(code=1008, message=b"Authentication required")
                return socket
        except (TimeoutError, ValidationError, TypeError):
            await socket.close(code=1008, message=b"Authentication required")
            return socket

        self.clients.add(socket)
        try:
            await socket.send_str(StateEvent(state=self.state).model_dump_json())
            async for message in socket:
                if message.type == WSMsgType.TEXT:
                    try:
                        await self.command(COMMAND.validate_json(message.data))
                    except (ValidationError, ValueError) as exc:
                        detail = (
                            str(exc) if not isinstance(exc, ValidationError) else "Invalid interface message."
                        )
                        await socket.send_str(ErrorEvent(message=detail).model_dump_json())
        finally:
            self.clients.discard(socket)
            if not self.clients:
                self.disconnect_pending()
        return socket

    async def close(self, _: web.Application) -> None:
        self.disconnect_pending()
        if self.task is not None:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(asyncio.shield(self.task), timeout=3)
            if not self.task.done():
                self.task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await self.task
        for client in tuple(self.clients):
            await client.close(code=1001, message=b"Bloom is shutting down")

    def application(self, dist: Path) -> web.Application:
        @web.middleware
        async def local_only(
            request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
        ) -> web.StreamResponse:
            if request.host != f"127.0.0.1:{self.port}":
                raise web.HTTPForbidden(text="Loopback host required")
            response = await handler(request)
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Cache-Control"] = "no-store"
            return response

        app = web.Application(middlewares=[local_only])
        app.router.add_get("/api/ws", self.websocket)

        async def index(_: web.Request) -> web.FileResponse:
            return web.FileResponse(dist / "index.html")

        app.router.add_get("/", index)
        if (dist / "assets").is_dir():
            app.router.add_static("/assets", dist / "assets")
        app.on_shutdown.append(self.close)
        return app
