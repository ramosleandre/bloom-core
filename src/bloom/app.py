"""Composition root: the only module that wires the blocks together.

The terminal demo wires mocks of B, C and D and the rule-based decision. The interactive
shell supports that demo and an explicit live composition with local assistants. Blocks
are wired here, and nowhere else.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import webbrowser
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aiohttp import web

from bloom.context.memory import Memory
from bloom.context.mock import MockContext
from bloom.core.audit import JsonlAudit
from bloom.core.contracts import (
    ActionDescriptor,
    ActionPlan,
    ApprovalRequest,
    ApprovalResponse,
    Candidate,
    ContextBundle,
    Interface,
    MenuChoice,
    Observation,
    RunState,
    Trigger,
)
from bloom.core.pipeline import handle_trigger
from bloom.decision.adapters import BACKENDS
from bloom.decision.ranker import DecisionRanker
from bloom.interface.bridge import MemoryCommand, MemoryEntry, MemoryView, ShellBridge
from bloom.interface.mock import MockInterface
from bloom.surface.mock import MockSurface


def audit_path() -> Path:
    return Path(os.environ.get("BLOOM_AUDIT_PATH", ".bloom/audit.jsonl"))


def memory_path() -> Path:
    return audit_path().with_name("memory.sqlite3")


_background: set[asyncio.Task[None]] = set()


def in_background(work: Coroutine[Any, Any, None]) -> None:
    task = asyncio.create_task(work)
    _background.add(task)  # asyncio only keeps a weak reference
    task.add_done_callback(_background.discard)


def memory_panel(memory: Memory) -> Callable[[MemoryCommand | None], MemoryView]:
    """What the shell may see and change in block B's memory."""

    def apply(command: MemoryCommand | None) -> MemoryView:
        try:
            if command is not None:
                if command.enabled is not None:
                    memory.enabled = command.enabled
                if command.preferences is not None:
                    memory.preferences = command.preferences
                if command.excluded is not None:
                    memory.excluded = command.excluded
                if command.forget is not None:
                    memory.forget(None if command.forget == "all" else command.forget)
            return MemoryView(
                enabled=memory.enabled,
                preferences=memory.preferences,
                excluded=memory.excluded,
                entries=[MemoryEntry(**entry._asdict()) for entry in memory.inspect()],
            )
        except (sqlite3.Error, OSError):
            return MemoryView(warning=f"The memory cannot be read. Close Bloom, then delete {memory.path}.")

    return apply


def habit_first(plan: ActionPlan, actions: list[ActionDescriptor], usual: str) -> ActionPlan:
    """The user's usual action first, in the same number of suggestions. Never adds a new action.

    Block B only reports the habit; choosing the order is not its job, so it is applied here.
    """
    known = next((a for a in actions if a.id == usual), None)
    if known is None or not plan.candidates or plan.candidates[0].action_id == known.id:
        return plan
    first = Candidate(action_id=known.id, label=known.label, prob=plan.candidates[0].prob)
    others = [c for c in plan.candidates if c.action_id != known.id]
    return plan.model_copy(
        update={
            "candidates": [first, *others][: len(plan.candidates)],
            "decided_by": f"{plan.decided_by}+habits",
        }
    )


def build_ranker() -> DecisionRanker:
    names = [n.strip() for n in os.environ.get("BLOOM_DECISION_BACKENDS", "rules").split(",")]
    return DecisionRanker([BACKENDS[n]() for n in names if n])


async def demo(interface: Interface | None = None) -> RunState:
    return await handle_trigger(
        Trigger(kind="hotkey", at=datetime.now(UTC)),
        surface=MockSurface(),
        context=MockContext(),
        ranker=build_ranker(),
        interface=interface if interface is not None else MockInterface(),
        audit=JsonlAudit(audit_path()),
    )


async def live(bridge: ShellBridge, interface: Interface) -> RunState:
    from bloom.context.local import LocalContext, for_writing
    from bloom.decision.adapters.ollama import OllamaGenerator
    from bloom.decision.adapters.systemone import DEFAULT_MODEL, SystemOneDecision
    from bloom.decision.contextual import ContextualRanker
    from bloom.surface.capture import capture, read_document
    from bloom.surface.local import CATALOG, LocalSurface

    request = bridge.request
    trigger = Trigger(kind="hotkey", at=datetime.now(UTC))
    # Block B's small model for easy questions. An empty name turns it off; a missing one is ignored.
    name = os.environ.get("BLOOM_SYSTEM1_MODEL", DEFAULT_MODEL)
    model = SystemOneDecision(name) if name else None
    context = LocalContext(Memory(memory_path()), model)

    async def observe_current() -> Observation:
        source = "Explicit text"
        if request.file_path:
            text = await read_document(Path(request.file_path))
            obs = Observation(
                trigger_id=trigger.id,
                app_bundle_id="local.document",
                window_title=Path(request.file_path).name,
                selected_text=text,
                captured_at=datetime.now(UTC),
            )
            source = "Local file (first 20 PDF pages, up to 48,000 characters)"
        elif request.text and request.text.strip():
            obs = Observation(
                trigger_id=trigger.id,
                app_bundle_id="user.input",
                selected_text=request.text.strip(),
                captured_at=datetime.now(UTC),
            )
        else:
            obs, source = await capture(trigger.id)
            if blocked := context.blocked(obs):
                raise ValueError(f"Bloom does not read {blocked}. See Memory, Private places.")
            if not obs.selected_text:
                text = await bridge.ask(
                    "No readable context was captured. Enter the text here, or cancel this action "
                    "and use the shortcut from Firefox/Chromium to capture again.",
                    [],
                )
                obs = obs.model_copy(update={"selected_text": text, "app_bundle_id": "user.input"})
                source = "Explicit text (automatic capture unavailable)"
        bridge.state = bridge.state.model_copy(
            update={
                "observation": obs,
                "context_source": source,
                "context_warning": (
                    "Long text: the model reads its most useful sentences, within 4,000 UTF-8 bytes. "
                    "Saving a note preserves the captured text."
                )
                if len((obs.selected_text or "").encode()) > 3200
                else None,
            }
        )
        await bridge.broadcast()
        return obs

    class CapturingSurface(LocalSurface):
        async def observe(self, trigger: Trigger) -> Observation:
            self.observation = await observe_current()
            return self.observation

    selected = request.action_id
    if selected is not None and selected not in {a.id for a in CATALOG}:
        raise ValueError("Unknown live action.")

    class SelectionInterface:
        async def show_pie(self, plan: ActionPlan) -> MenuChoice:
            if selected:
                bridge.state = bridge.state.model_copy(update={"phase": "preparing", "action_id": selected})
                await bridge.broadcast()
                return MenuChoice(action_id=selected, shown_at=datetime.now(UTC))
            return await interface.show_pie(plan)

        async def ask_approval(self, req: ApprovalRequest) -> ApprovalResponse:
            return await interface.ask_approval(req)

    class ScreenRanker(ContextualRanker):
        """The live menu rules look for words: they read the screen only, then the habits apply."""

        async def rank(self, bundle: ContextBundle, actions: list[ActionDescriptor]) -> ActionPlan:
            screen = [f for f in bundle.fragments if f.source.startswith("device.")]
            plan = await super().rank(bundle.model_copy(update={"fragments": screen}), actions)
            return habit_first(plan, actions, context.seen.usual if context.seen else "")

    class PersonalGenerator(OllamaGenerator):
        async def generate(self, bundle: ContextBundle, instruction: str) -> str:
            return await super().generate(*for_writing(bundle, instruction))

    if model:
        in_background(model.warm())  # while the screen is being read
    run = await handle_trigger(
        trigger,
        surface=CapturingSurface(
            Observation(trigger_id=trigger.id, app_bundle_id="pending", captured_at=datetime.now(UTC)),
            PersonalGenerator(),
            bridge.ask,
            Path(os.environ.get("BLOOM_OUTPUT_DIR", ".bloom/outputs")),
        ),
        context=context,
        ranker=ScreenRanker(),
        interface=SelectionInterface(),
        audit=JsonlAudit(audit_path()),
    )
    with contextlib.suppress(sqlite3.Error, OSError):  # the action is done: its result comes first
        context.remember(run)
    if model:
        in_background(model.warm())  # the text generator may have pushed it out of memory
    return run


def main() -> None:
    parser = argparse.ArgumentParser(description="Bloom: terminal demo or interactive shell")
    parser.add_argument("--ui", action="store_true", help="Open the optional browser development preview")
    parser.add_argument("--live", action="store_true", help="Use real local assistants instead of mocks")
    parser.add_argument("--desktop", action="store_true", help="Open the interactive Tauri desktop shell")
    parser.add_argument("--no-open", action="store_true", help="Serve the UI without opening a browser")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.live:
        os.environ["BLOOM_MODE"] = "live"
    if args.ui or args.desktop:
        serve_ui(port=args.port, desktop=args.desktop, open_browser=not args.no_open)
        return
    run = asyncio.run(demo())
    print("Bloom: demo run (blocks B, C and D mocked, rule-based decision)")
    if run.plan:
        menu = " | ".join(f"{c.label} {c.prob:.2f}" for c in run.plan.candidates)
        print(f"  menu        {menu}   (decided by {run.plan.decided_by})")
    if run.chosen:
        print(f"  chosen      {run.chosen.preview}")
    if run.effective is not None:
        print(f"  risk        {run.effective.name}")
    for reason in run.gate_reasons:
        print(f"  approval    requested: {reason}")
    if run.approval:
        print(f"  response    {run.approval.verdict} (mocked)")
    detail = f": {run.result.detail}" if run.result else ""
    print(f"  status      {run.status.value}{detail}")
    print("  timings     " + " · ".join(f"{k} {v} ms" for k, v in run.timings_ms.items()))
    print(f"  audit       {audit_path()}")


def serve_ui(*, port: int, desktop: bool, open_browser: bool) -> None:
    root = Path(__file__).resolve().parents[2]
    shell = root / "shell"
    dist = shell / "dist"
    if not (dist / "index.html").is_file():
        raise SystemExit("Build the shell first: make ui-setup && make ui-build")
    if not 1024 <= port <= 65535:
        raise SystemExit("Use a port between 1024 and 65535.")
    if desktop and port != 8765:
        raise SystemExit("The desktop prototype uses port 8765. Use --ui for a custom port.")
    if desktop and sys.platform.startswith("linux"):
        pkg_config = shutil.which("pkg-config")
        if (
            pkg_config is None
            or subprocess.run(  # noqa: S603 -- fixed dependency probe
                [pkg_config, "--exists", "gtk+-3.0", "webkit2gtk-4.1"], check=False
            ).returncode
        ):
            raise SystemExit(
                "Tauri needs GTK 3 and WebKitGTK 4.1 development libraries. "
                "See shell/README.md for installation. make ui-preview is available for browser-only testing."
            )
    real = os.environ.get("BLOOM_MODE", "demo") == "live"

    async def run(interface: Interface) -> RunState:
        return await live(bridge, interface) if real else await demo(interface)

    memory = memory_panel(Memory(memory_path())) if real else None
    bridge = ShellBridge(run, audit_path(), port=port, live=real, memory=memory)
    try:
        asyncio.run(_serve_ui(bridge, shell, desktop=desktop, open_browser=open_browser))
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc


async def _serve_ui(bridge: ShellBridge, shell: Path, *, desktop: bool, open_browser: bool) -> None:
    """Keep the Python bridge alive exactly as long as the desktop development process."""
    runner = web.AppRunner(bridge.application(shell / "dist"), access_log=None)
    process: asyncio.subprocess.Process | None = None
    exited: asyncio.Task[int] | None = None
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    with contextlib.suppress(NotImplementedError):
        loop.add_signal_handler(signal.SIGTERM, stop.set)
    stopped = asyncio.create_task(stop.wait())
    try:
        await runner.setup()
        await web.TCPSite(runner, host="127.0.0.1", port=bridge.port).start()
        if desktop:
            npm = shutil.which("npm")
            if npm is None:
                raise RuntimeError("npm is required for the Tauri development shell.")
            mode = "local assistants" if bridge.state.mode == "live" else "Python demo"
            print(f"Bloom: Tauri desktop frontend (connected to the {mode})")
            print("  UI edits reload inside the app. Close the app or press Ctrl+C here to stop.")
            process = await asyncio.create_subprocess_exec(
                npm,
                "run",
                "tauri",
                "dev",
                cwd=shell,
                env={
                    **os.environ,
                    "CARGO_BUILD_JOBS": os.environ.get("CARGO_BUILD_JOBS", "1"),
                    "BLOOM_UI_URL": f"http://127.0.0.1:1420/#token={bridge.token}",
                },
                start_new_session=sys.platform != "win32",
            )
            exited = asyncio.create_task(process.wait())
            await asyncio.wait({stopped, exited}, return_when=asyncio.FIRST_COMPLETED)
            if exited.done() and exited.result():
                raise RuntimeError(f"Tauri exited with status {exited.result()}. See the build output above.")
        else:
            url = f"http://127.0.0.1:{bridge.port}/#token={bridge.token}"
            mode = (
                "local assistants"
                if bridge.state.mode == "live"
                else "real choices, simulated context and actions"
            )
            print(f"Bloom: browser development preview ({mode})")
            print(f"  Open: {url}")
            print("  Press Ctrl+C here to stop Bloom.")
            if open_browser:
                await asyncio.to_thread(webbrowser.open, url)
            await stopped
    finally:
        if process is not None:
            with contextlib.suppress(ProcessLookupError):
                if sys.platform == "win32":
                    if process.returncode is None:
                        process.terminate()
                else:
                    os.killpg(process.pid, signal.SIGTERM)
            if process.returncode is None:
                try:
                    await asyncio.wait_for(process.wait(), timeout=5)
                except TimeoutError:
                    if sys.platform == "win32":
                        process.kill()
                    else:
                        with contextlib.suppress(ProcessLookupError):
                            os.killpg(process.pid, signal.SIGKILL)
                    await process.wait()
        for task in (stopped, exited):
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        await runner.cleanup()
        with contextlib.suppress(NotImplementedError):
            loop.remove_signal_handler(signal.SIGTERM)
