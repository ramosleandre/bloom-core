import asyncio
import contextlib
import json
import os
import tempfile
from pathlib import Path

import aiohttp
from aiohttp import web

ROOT = Path(__file__).resolve().parents[2]
NATIVE = os.environ.get("BLOOM_FIREFOX_NATIVE") == "1"


async def main():
    with tempfile.TemporaryDirectory(prefix="bloom-firefox-") as tmp:
        app = web.Application()
        app.router.add_get(
            "/",
            lambda r: web.Response(
                text=(
                    "<title>Course fixture</title><main><article>"
                    "<p>Photosynthesis <strong>uses sunlight</strong> to produce <a href='https://example.invalid/'>glucose</a>.</p>"
                    "<p>Plants release oxygen.</p></article></main>"
                ),
                content_type="text/html",
            ),
        )
        app.router.add_get(
            "/game",
            lambda r: web.Response(
                text=(
                    "<title>Deadlock article fixture</title><main><article>"
                    "<p>Deadlock fixture: two teams contest an arena.</p>"
                    "<p>Each team protects a base.</p></article></main>"
                ),
                content_type="text/html",
            ),
        )
        app.router.add_get(
            "/lesson",
            lambda r: web.Response(
                text=(
                    "<title>Korean lesson fixture</title><main><article>"
                    "<p>Korean vocabulary fixture: words are grouped by category.</p>"
                    "<p>Click each word to hear it.</p></article></main>"
                ),
                content_type="text/html",
            ),
        )
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 9941)
        await site.start()
        log = asyncio.subprocess.DEVNULL
        proc = await asyncio.create_subprocess_exec(
            str(ROOT / ".bloom/tools/geckodriver"),
            "--port",
            "4447",
            env={**os.environ, "XDG_RUNTIME_DIR": tmp},
            stdout=log,
            stderr=log,
        )
        sid = None
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=45)) as http:

            async def call(method, path, body=None):
                async with http.request(method, "http://127.0.0.1:4447" + path, json=body) as r:
                    data = await r.json()
                    if r.status >= 400:
                        raise RuntimeError(str(data))
                    return data["value"]

            try:
                for _ in range(50):
                    try:
                        await call("GET", "/status")
                        break
                    except aiohttp.ClientError:
                        await asyncio.sleep(0.1)
                result = await call(
                    "POST",
                    "/session",
                    {
                        "capabilities": {
                            "alwaysMatch": {
                                "browserName": "firefox",
                                "moz:firefoxOptions": {
                                    "binary": "/usr/bin/firefox",
                                    "args": [] if NATIVE else ["-headless"],
                                    "prefs": {"accessibility.force_disabled": 0},
                                },
                            }
                        }
                    },
                )
                sid = result["sessionId"]
                print("Firefox session ready", flush=True)
                if not NATIVE:
                    print(
                        await call(
                            "POST",
                            f"/session/{sid}/moz/addon/install",
                            {"path": str(ROOT / ".bloom/firefox-extension"), "temporary": True},
                        ),
                        flush=True,
                    )
                await call("POST", f"/session/{sid}/url", {"url": "http://127.0.0.1:9941/"})
                folder = Path(tmp) / f"bloom-capture-{os.getuid()}"
                for _ in range(1 if NATIVE else 50):
                    sockets = list(folder.glob("*.sock"))
                    if sockets:
                        break
                    await asyncio.sleep(0.1)
                if not sockets and not NATIVE:
                    raise RuntimeError("Native host did not connect")

                async def capture():
                    if NATIVE:
                        await asyncio.sleep(0.4)
                        process = await asyncio.create_subprocess_exec(
                            "gjs",
                            "-m",
                            str(ROOT / "src/bloom/surface/scripts/capture.js"),
                            stdout=asyncio.subprocess.PIPE,
                        )
                        stdout, _ = await asyncio.wait_for(process.communicate(), 4)
                        return json.loads(stdout)
                    reader, writer = await asyncio.open_unix_connection(str(sockets[0]))
                    writer.write(b"capture")
                    await writer.drain()
                    raw = await asyncio.wait_for(reader.read(), 4)
                    writer.close()
                    await writer.wait_closed()
                    return json.loads(raw)

                d = await capture()
                print("Document capture:", {k: v for k, v in d.items() if k != "text"}, flush=True)
                if "Photosynthesis" not in d.get("text", ""):
                    raise RuntimeError(str(d))
                await call(
                    "POST",
                    f"/session/{sid}/execute/sync",
                    {
                        "script": (
                            "const r=document.createRange();"
                            "r.selectNodeContents(document.querySelector('article p'));"
                            "const s=getSelection();s.removeAllRanges();s.addRange(r);"
                        ),
                        "args": [],
                    },
                )
                d = await capture()
                if d["text"] != "Photosynthesis uses sunlight to produce glucose.":
                    raise RuntimeError(str(d))
                for selector, start, end, expected in [("strong", 5, 13, "sunlight"), ("a", 0, 4, "gluc")]:
                    await call(
                        "POST",
                        f"/session/{sid}/execute/sync",
                        {
                            "script": "const n=document.querySelector(arguments[0]).firstChild;"
                            "const r=document.createRange();r.setStart(n,arguments[1]);"
                            "r.setEnd(n,arguments[2]);"
                            "getSelection().removeAllRanges();getSelection().addRange(r);",
                            "args": [selector, start, end],
                        },
                    )
                    selected = await capture()
                    if selected.get("text") != expected:
                        raise RuntimeError("Inline selection range was not preserved: " + str(selected))
                await call(
                    "POST",
                    f"/session/{sid}/execute/sync",
                    {
                        "script": (
                            "const r=document.createRange();"
                            "r.selectNodeContents(document.querySelector('article'));"
                            "const s=getSelection();s.removeAllRanges();s.addRange(r);"
                        ),
                        "args": [],
                    },
                )
                d = await capture()
                if "Photosynthesis" not in d.get("text", "") or "Plants release oxygen." not in d.get(
                    "text", ""
                ):
                    raise RuntimeError("Multi-paragraph selection was truncated: " + str(d))
                original = await call("GET", f"/session/{sid}/window")
                await call("POST", f"/session/{sid}/url", {"url": "http://127.0.0.1:9941/game"})
                lesson = await call("POST", f"/session/{sid}/window/new", {"type": "tab"})
                await call("POST", f"/session/{sid}/window", {"handle": lesson["handle"]})
                await call("POST", f"/session/{sid}/url", {"url": "http://127.0.0.1:9941/lesson"})

                async def select_paragraph():
                    await call(
                        "POST",
                        f"/session/{sid}/execute/sync",
                        {
                            "script": "const r=document.createRange();"
                            "r.selectNodeContents(document.querySelector('p'));"
                            "const s=getSelection();s.removeAllRanges();s.addRange(r);",
                            "args": [],
                        },
                    )

                await select_paragraph()
                d = await capture()
                if "Korean vocabulary" not in d.get("text", ""):
                    raise RuntimeError("Newer lesson tab not captured: " + str(d))
                await call("POST", f"/session/{sid}/window", {"handle": original})
                await select_paragraph()
                d = await capture()
                if d.get("text") != "Deadlock fixture: two teams contest an arena.":
                    raise RuntimeError("Inactive tab contaminated the selection: " + str(d))
                await call(
                    "POST",
                    f"/session/{sid}/execute/sync",
                    {"script": "getSelection().removeAllRanges();", "args": []},
                )
                d = await capture()
                if "Deadlock fixture" not in d.get("text", "") or "Korean" in d.get("text", ""):
                    raise RuntimeError("Inactive tab contaminated the document: " + str(d))
                if "Deadlock" not in d.get("title", ""):
                    raise RuntimeError("Capture title does not match the active document: " + str(d))
                print(
                    "Firefox document, selection, multi-paragraph and older-tab isolation PASS",
                    flush=True,
                )
            finally:
                if sid:
                    with contextlib.suppress(Exception):
                        await call("DELETE", f"/session/{sid}")
                if proc.returncode is None:
                    proc.terminate()
                    await proc.wait()
                await runner.cleanup()


asyncio.run(main())
