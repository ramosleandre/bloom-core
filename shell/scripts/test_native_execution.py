"""Opt-in actual Tauri/WebKit execution-window check on an isolated local bridge."""
# ruff: noqa: S101 -- assertions are the purpose of this opt-in integration check

import asyncio
import base64
import contextlib
import ctypes
import json
import os
import signal
import tempfile
from pathlib import Path
from uuid import uuid4

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer
from native_x11 import activate_window, owned_windows, window_state

ROOT = Path(__file__).resolve().parents[2]


def desktop_pointer(x: int | None = None, y: int | None = None) -> tuple[int, int]:
    """Read/warp the XWayland pointer for this opt-in desktop test; caller restores it."""
    lib = ctypes.CDLL("libX11.so.6")
    lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
    lib.XOpenDisplay.restype = ctypes.c_void_p
    lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    lib.XDefaultRootWindow.restype = ctypes.c_ulong
    lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
    lib.XFlush.argtypes = [ctypes.c_void_p]
    lib.XWarpPointer.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_int,
        ctypes.c_int,
    ]
    lib.XQueryPointer.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_uint),
    ]
    display = lib.XOpenDisplay(None)
    if not display:
        raise RuntimeError("An X11/XWayland display is required for the native cursor check.")
    try:
        root = lib.XDefaultRootWindow(display)
        root_return, child = ctypes.c_ulong(), ctypes.c_ulong()
        root_x, root_y, win_x, win_y = (ctypes.c_int() for _ in range(4))
        mask = ctypes.c_uint()
        lib.XQueryPointer(
            display,
            root,
            ctypes.byref(root_return),
            ctypes.byref(child),
            ctypes.byref(root_x),
            ctypes.byref(root_y),
            ctypes.byref(win_x),
            ctypes.byref(win_y),
            ctypes.byref(mask),
        )
        if x is not None and y is not None:
            lib.XWarpPointer(display, 0, root, 0, 0, 0, 0, x, y)
            lib.XFlush(display)
        return root_x.value, root_y.value
    finally:
        lib.XCloseDisplay(display)


async def main() -> None:
    native_x11 = os.environ.get("BLOOM_NATIVE_X11") == "1"
    cursor_moved = False
    with tempfile.TemporaryDirectory(prefix="bloom-native-check-") as tmp:
        processes = []
        session_id = None
        requested = asyncio.Event()
        release = asyncio.Event()
        model_app = web.Application()

        async def metadata(request):
            return web.json_response({"details": {"format": "gguf"}})

        async def generate(request):
            requested.set()
            await release.wait()
            return web.json_response({"response": "Native translated passage.", "done": True})

        model_app.router.add_post("/api/show", metadata)
        model_app.router.add_post("/api/generate", generate)
        model = TestServer(model_app)
        await model.start_server()
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=35)) as http:

            async def launch(*args, **kwargs):
                process = await asyncio.create_subprocess_exec(*args, start_new_session=True, **kwargs)
                processes.append(process)
                return process

            async def driver(method, path, data=None):
                async with http.request(method, "http://127.0.0.1:4445" + path, json=data) as response:
                    value = await response.json()
                    if response.status >= 400:
                        raise RuntimeError(str(value))
                    return value["value"]

            async def evaluate(script):
                return await driver(
                    "POST", f"/session/{session_id}/execute/sync", {"script": script, "args": []}
                )

            async def wait_until(predicate, label):
                for _ in range(100):
                    if await predicate():
                        return
                    await asyncio.sleep(0.15)
                raise RuntimeError("Timed out: " + label)

            async def contains(text):
                return text in await evaluate("return document.body.innerText")

            async def handles():
                return await driver("GET", f"/session/{session_id}/window/handles")

            async def switch(handle):
                await driver("POST", f"/session/{session_id}/window", {"handle": handle})

            async def close_execution():
                current = await driver("GET", f"/session/{session_id}/window")
                # Close the actual Tauri window, as Escape does. WebDriver's /window close
                # only closes the WebKit view and leaves its native host in Tauri's registry.
                await evaluate(
                    "window.__TAURI_INTERNALS__.invoke('close_execution').catch(error=>console.error(error));"
                )

                async def gone():
                    return current not in await handles()

                await wait_until(gone, "native window destruction")

            async def fill(selector, text):
                await evaluate(
                    "const node=document.querySelector(" + json.dumps(selector) + ");"
                    "Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(node,"
                    + json.dumps(text)
                    + ");node.dispatchEvent(new Event('input',{bubbles:true}));"
                )

            async def click(text):
                await evaluate(
                    "[...document.querySelectorAll('button')].find(node=>node.textContent.trim()==="
                    + json.dumps(text)
                    + ").click()"
                )

            async def new_window(previous):
                async def appeared():
                    return bool(set(await handles()) - set(previous))

                await wait_until(appeared, "execution window creation")
                handle = next(iter(set(await handles()) - set(previous)))
                await switch(handle)
                await wait_until(
                    lambda: evaluate(
                        "return !!document.querySelector('.execution-heading h1') && "
                        "document.querySelector('.execution-heading h1').textContent !== 'Your action'"
                    ),
                    "execution view connection",
                )
                return handle

            try:
                backend = await launch(
                    str(ROOT / ".venv/bin/python"),
                    "-u",
                    "-m",
                    "bloom",
                    "--ui",
                    "--live",
                    "--no-open",
                    "--port",
                    "9877",
                    cwd=ROOT,
                    env={
                        **os.environ,
                        "BLOOM_AUDIT_PATH": tmp + "/audit.jsonl",
                        "BLOOM_OUTPUT_DIR": tmp + "/outputs",
                        "BLOOM_OLLAMA_URL": str(model.make_url("/")).rstrip("/"),
                    },
                    stdout=asyncio.subprocess.PIPE,
                )
                while True:
                    line = await asyncio.wait_for(backend.stdout.readline(), 10)
                    if b"Open: " in line:
                        url = (
                            line.decode()
                            .strip()
                            .split("Open: ", 1)[1]
                            .replace(":9877/", ":1420/?bridge_port=9877")
                        )
                        break
                    if not line:
                        raise RuntimeError("Isolated backend exited")
                await launch(
                    "npm",
                    "run",
                    "dev",
                    cwd=ROOT / "shell",
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )

                async def vite_ready():
                    try:
                        async with http.get("http://127.0.0.1:1420") as response:
                            return response.status == 200
                    except aiohttp.ClientError:
                        return False

                await wait_until(vite_ready, "Vite")
                automation = await launch(
                    "WebKitWebDriver",
                    "--port=4445",
                    env={
                        **os.environ,
                        "GDK_BACKEND": "x11",
                        "BLOOM_UI_URL": url,
                        "TAURI_WEBVIEW_AUTOMATION": "true",
                        "XDG_DATA_HOME": tmp + "/data",
                        "XDG_CACHE_HOME": tmp + "/cache",
                        # Exercise the desktop-root path independently of GNOME, whose
                        # compositor may ignore XWarpPointer while updating the X11 cache.
                        **({"XDG_CURRENT_DESKTOP": "X11"} if native_x11 else {}),
                    },
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.PIPE,
                )

                async def driver_ready():
                    try:
                        return bool(await driver("GET", "/status"))
                    except aiohttp.ClientError:
                        return False

                await wait_until(driver_ready, "WebKit driver")
                session = await driver(
                    "POST",
                    "/session",
                    {
                        "capabilities": {
                            "alwaysMatch": {
                                "browserName": "wry",
                                "webkitgtk:browserOptions": {
                                    "binary": str(ROOT / "shell/src-tauri/target/debug/bloom-shell")
                                },
                            }
                        }
                    },
                )
                session_id = session["sessionId"]
                await wait_until(lambda: contains("Core connected"), "main window connection")
                main_handle = await driver("GET", f"/session/{session_id}/window")
                initial = await handles()
                await evaluate("document.querySelector('.context-input summary').click()")
                await fill(
                    'textarea[aria-label="Context text"]', "Native captured context for one execution."
                )
                await click("Save a note")
                result_handle = await new_window(initial)
                await wait_until(lambda: contains("Review before saving"), "approval inside dedicated window")
                note = "## Native verified\n\n- **Saved** from its own window."
                await fill('textarea[aria-label="Edit prepared text"]', note)
                await click("Approve action")
                await wait_until(lambda: contains("Saved to"), "real saved result")
                audit_text = await asyncio.to_thread(Path(tmp + "/audit.jsonl").read_text)
                records = [json.loads(line) for line in audit_text.splitlines()]
                result = json.loads(records[-1]["result"]["detail"])
                assert await asyncio.to_thread(Path(result["path"]).read_text) == note
                assert (
                    await evaluate("return document.querySelector('.formatted-text strong').textContent")
                    == "Saved"
                )
                screenshot = await driver("GET", f"/session/{session_id}/screenshot")
                await asyncio.to_thread(
                    (ROOT / ".bloom/native-execution.png").write_bytes, base64.b64decode(screenshot)
                )
                await close_execution()
                await switch(main_handle)

                assert await evaluate("return document.querySelector('.context-input') !== null")
                await evaluate("document.querySelector('.activity-row').click()")
                # The main view may receive completion just after the result view; an
                # automatic reveal can recreate it between native close and Activity.
                reopened = await new_window(initial)
                await wait_until(lambda: contains("Native verified"), "saved result reopening")
                await evaluate("document.querySelector('.context-preview summary').click()")
                assert (
                    await evaluate("return document.querySelector('.context-preview pre').textContent")
                    == "Native captured context for one execution."
                )
                assert reopened != result_handle
                await evaluate("document.querySelector('.followup-actions summary').click()")
                previous = await handles()
                await click("Draft a reply")
                await new_window(previous)
                await wait_until(lambda: contains("What should the reply say?"), "question window")
                await close_execution()
                await switch(main_handle)
                previous = await handles()
                await evaluate(
                    "window.__TAURI_INTERNALS__.invoke('plugin:event|emit_to',"
                    "{target:{kind:'AnyLabel',label:'main'},event:'bloom-trigger',payload:null});"
                )
                protected = await new_window(previous)
                await wait_until(lambda: contains("What should the reply say?"), "pending question recovery")
                execution_id = await evaluate("return new URLSearchParams(location.search).get('execution')")
                for _ in range(4):
                    outcome = await driver(
                        "POST",
                        f"/session/{session_id}/execute/async",
                        {
                            "script": "const done=arguments[arguments.length-1];"
                            "window.__TAURI_INTERNALS__.invoke('open_execution',arguments[0])"
                            ".then(()=>done(true),error=>done(String(error)));",
                            "args": [{"executionId": str(uuid4()), "activeExecutionId": execution_id}],
                        },
                    )
                    assert outcome is True, outcome

                async def bounded():
                    current = await handles()
                    return protected in current and len(current) == len(initial) + 3

                await wait_until(bounded, "three-view limit and active-question protection")
                await switch(protected)
                await click("Cancel current action")
                await wait_until(lambda: contains("Action cancelled."), "explicit cancellation")
                audit_text = await asyncio.to_thread(Path(tmp + "/audit.jsonl").read_text)
                assert [json.loads(line)["status"] for line in audit_text.splitlines()] == [
                    "done",
                    "cancelled",
                ]

                await switch(main_handle)
                previous = await handles()
                native_before = set(
                    await asyncio.to_thread(owned_windows, automation.pid, "Bloom · Your action")
                )
                await click("Translate")
                language_handle = await new_window(previous)
                await wait_until(
                    lambda: contains("Translate into which language?"), "translation clarification"
                )
                language_id = await evaluate("return new URLSearchParams(location.search).get('execution')")
                language_xid = None

                async def identify_native_result():
                    nonlocal language_xid
                    current = set(
                        await asyncio.to_thread(owned_windows, automation.pid, "Bloom · Your action")
                    )
                    added = current - native_before
                    if len(added) == 1:
                        language_xid = added.pop()
                        return True
                    return False

                await wait_until(identify_native_result, "native result identity")
                before_processing = await handles()
                await click("English")
                await asyncio.wait_for(requested.wait(), 5)
                # Reused overlay is a real existing native view, never another webview.
                # Inspect geometry/focus from main without focusing the click-through view.
                await switch(main_handle)
                assert await evaluate("return document.querySelector('.context-input') !== null")

                # Native invoke promises must be awaited through the WebDriver async endpoint.
                async def invoke(command, args):
                    value = await driver(
                        "POST",
                        f"/session/{session_id}/execute/async",
                        {
                            "script": "const done=arguments[arguments.length-1];"
                            "window.__TAURI_INTERNALS__.invoke(arguments[0],arguments[1])"
                            ".then(value=>done(value),error=>done({error:String(error)}));",
                            "args": [command, args],
                        },
                    )
                    if isinstance(value, dict) and "error" in value:
                        raise RuntimeError(f"Native command {command}: {value['error']}")
                    return value

                async def sized():
                    size = await invoke("plugin:window|inner_size", {"label": "pie"})
                    assert "error" not in size, size
                    return size.get("width") == 280 and size.get("height") == 64

                await wait_until(sized, "small processing overlay geometry")
                assert await invoke("plugin:window|is_visible", {"label": "pie"}) is True
                assert await invoke("plugin:window|is_focused", {"label": "pie"}) is False
                assert await invoke("plugin:window|is_visible", {"label": "run-" + language_id}) is False
                original_pointer = await asyncio.to_thread(desktop_pointer)

                async def compositor_pointer():
                    if native_x11 or "gnome" not in os.environ.get("XDG_CURRENT_DESKTOP", "").lower():
                        return None
                    probe = await asyncio.create_subprocess_exec(
                        "gdbus",
                        "call",
                        "--session",
                        "--dest",
                        "com.bloom.Desktop",
                        "--object-path",
                        "/com/bloom/Desktop",
                        "--method",
                        "com.bloom.Desktop.GetPointer",
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.DEVNULL,
                    )
                    stdout, _ = await probe.communicate()
                    return stdout.decode().strip()

                try:
                    # Keep test movements inside its focused X11 client. GNOME may still
                    # update only XWayland's cache and ignore physical pointer movement.
                    await invoke("show_main", {})

                    async def main_focused():
                        return await invoke("plugin:window|is_focused", {"label": "main"}) is True

                    await wait_until(main_focused, "test window focus for pointer movement")
                    corner = await invoke("plugin:window|outer_position", {"label": "main"})
                    await asyncio.to_thread(desktop_pointer, corner["x"] + 250, corner["y"] + 250)
                    await asyncio.sleep(0.25)
                    first = await invoke("plugin:window|outer_position", {"label": "pie"})
                    first_pointer = await asyncio.to_thread(desktop_pointer)
                    first_stage = await compositor_pointer()
                    await asyncio.to_thread(desktop_pointer, corner["x"] + 450, corner["y"] + 300)
                    await asyncio.sleep(0.25)
                    second = await invoke("plugin:window|outer_position", {"label": "pie"})
                    cursor_moved = abs(second["x"] - first["x"]) > 40
                    if not cursor_moved:
                        second_stage = await compositor_pointer()
                        assert not native_x11 and first_stage and first_stage == second_stage, (
                            first,
                            second,
                            first_pointer,
                            await asyncio.to_thread(desktop_pointer),
                            first_stage,
                            second_stage,
                        )
                        print(
                            "SKIP physical cursor movement: GNOME ignores XWayland warps; "
                            "run BLOOM_NATIVE_X11=1 for desktop-root movement validation.",
                            flush=True,
                        )
                finally:
                    await asyncio.to_thread(desktop_pointer, *original_pointer)
                assert set(await handles()) == set(before_processing)
                # Ask the main controller for the small cancellation panel while processing.
                await switch(main_handle)
                await evaluate(
                    "window.__TAURI_INTERNALS__.invoke('plugin:event|emit_to',{target:{kind:'AnyLabel',label:'main'},event:'bloom-trigger',payload:null});"
                )

                async def controls_visible():
                    return await invoke("plugin:window|is_visible", {"label": "run-" + language_id}) is True

                await wait_until(controls_visible, "visible shortcut controls")
                await switch(language_handle)
                await wait_until(lambda: contains("Cancel current action"), "shortcut processing controls")
                assert await evaluate("return document.querySelector('.context-preview') === null")
                await switch(main_handle)
                await invoke("hide_execution", {"executionId": language_id})

                async def cover_with_other_app():
                    peer = await launch(
                        "gjs",
                        "-m",
                        str(ROOT / "shell/tests/native-foreground-peer.js"),
                        env={**os.environ, "GDK_BACKEND": "x11"},
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE,
                    )
                    assert peer.stdout is not None
                    assert await asyncio.wait_for(peer.stdout.readline(), 5) == b"MAPPED\n"

                    async def activate_peer():
                        title = "Bloom foreground test · competing application"
                        windows = await asyncio.to_thread(owned_windows, peer.pid, title)
                        if len(windows) != 1:
                            return False
                        await asyncio.to_thread(activate_window, peer.pid, windows[0], title)
                        return True

                    await wait_until(activate_peer, "test application activation")
                    assert await asyncio.wait_for(peer.stdout.readline(), 5) == b"FOCUSED\n"
                    assert await invoke("plugin:window|is_focused", {"label": "main"}) is False
                    return peer

                async def result_in_front():
                    args = {"label": "run-" + language_id}
                    native = await asyncio.to_thread(window_state, language_xid)
                    return await invoke("plugin:window|is_visible", args) is True and (
                        native["focused"] or native["above"]
                    )

                peer = await cover_with_other_app()
                release.set()
                # Inspect from the background main view before WebDriver can focus the result.
                await wait_until(result_in_front, "background completion foreground priority")
                peer.terminate()
                await peer.wait()
                await switch(language_handle)
                await wait_until(lambda: contains("Native translated passage."), "automatic result reveal")

                async def normal_after_focus():
                    native = await asyncio.to_thread(window_state, language_xid)
                    return native["focused"] and not native["above"]

                # Embedded WebKit does not implement WebDriver pointer clicks. Exercise
                # a real Focused event with an explicit WM request scoped to our own PID group.
                await asyncio.to_thread(activate_window, automation.pid, language_xid, "Bloom · Your action")
                await wait_until(normal_after_focus, "foreground priority released after activation")

                await close_execution()
                await switch(main_handle)
                peer = await cover_with_other_app()
                previous = await handles()
                native_before = set(
                    await asyncio.to_thread(owned_windows, automation.pid, "Bloom · Your action")
                )
                await invoke("open_execution", {"executionId": language_id, "activeExecutionId": None})
                await wait_until(identify_native_result, "recreated native result identity")
                await wait_until(result_in_front, "recreated result foreground priority")
                peer.terminate()
                await peer.wait()
                await new_window(previous)
                await wait_until(lambda: contains("Native translated passage."), "foreground saved result")

                async def overlay_hidden():
                    return await invoke("plugin:window|is_visible", {"label": "pie"}) is False

                await wait_until(overlay_hidden, "processing overlay dismissal on result")
                assert await invoke("plugin:window|is_visible", {"label": "main"}) is True

                # Progress must restore the same view to an interactive, full-sized menu.
                await switch(main_handle)
                await click("Use this context")

                async def menu_sized():
                    size = await invoke("plugin:window|inner_size", {"label": "pie"})
                    return (
                        size.get("width") == 480
                        and size.get("height") == 480
                        and await invoke("plugin:window|is_visible", {"label": "pie"}) is True
                    )

                await wait_until(menu_sized, "restored menu geometry")
                pie_handle = next(handle for handle in initial if handle != main_handle)
                await switch(pie_handle)
                await wait_until(lambda: contains("esc to close"), "interactive menu after progress")
                assert await invoke("plugin:window|is_focused", {"label": "pie"}) is True
                await evaluate("document.querySelector('[aria-label=\"Cancel action selection\"]').click()")
                await switch(main_handle)

                await wait_until(overlay_hidden, "restored menu dismissal")

                def memory_report():
                    group = Path("/proc/self/cgroup").read_text().strip().split("::", 1)[1]
                    folder = Path("/sys/fs/cgroup" + group)
                    if folder.name == "bloom-native-check.scope":
                        report = {
                            "peak_bytes": int((folder / "memory.peak").read_text()),
                            "limit_bytes": int((folder / "memory.max").read_text()),
                            "events": (folder / "memory.events").read_text(),
                            "cursor_source": "x11" if native_x11 else "desktop-default",
                            "cursor_movement_verified": cursor_moved,
                        }
                        (ROOT / ".bloom/native-memory.json").write_text(json.dumps(report, indent=2) + "\n")
                        mode = "x11" if native_x11 else "desktop"
                        (ROOT / f".bloom/native-memory-{mode}.json").write_text(
                            json.dumps(report, indent=2) + "\n"
                        )

                await asyncio.to_thread(memory_report)
                print(
                    "PASS native windows: approval, file, formatted result, close/reopen, "
                    "context, pending question, cancellation, three-view memory cap, "
                    "non-focusing status, shortcut controls, result reveal and menu restoration; "
                    f"foreground completion/recreation; cursor movement verified={cursor_moved}",
                    flush=True,
                )
            finally:

                def report_events():
                    group = Path("/proc/self/cgroup").read_text().strip().split("::", 1)[1]
                    events = Path("/sys/fs/cgroup" + group + "/memory.events")
                    if events.exists():
                        print("Native check memory events:", events.read_text(), flush=True)

                await asyncio.to_thread(report_events)
                if session_id:
                    with contextlib.suppress(Exception):
                        await driver("DELETE", f"/session/{session_id}")
                release.set()
                await model.close()
                for process in reversed(processes):
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGTERM)
                    if process.returncode is None:
                        with contextlib.suppress(TimeoutError):
                            await asyncio.wait_for(process.wait(), 5)
                    if process.stderr is not None:
                        diagnostics = await process.stderr.read()
                        if diagnostics:
                            await asyncio.to_thread(
                                (ROOT / ".bloom/native-check.stderr.log").write_bytes, diagnostics
                            )
                            print(diagnostics.decode(errors="replace")[:4000], flush=True)


if __name__ == "__main__":
    asyncio.run(main())
