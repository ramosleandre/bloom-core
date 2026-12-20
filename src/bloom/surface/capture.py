"""Bounded, read-only desktop capture and explicit local document input."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from bloom.core.contracts import Observation

MAX_TEXT = 48000


async def capture(trigger_id: UUID) -> tuple[Observation, str]:
    script = Path(__file__).with_name("scripts") / "capture.js"
    data: dict = {}

    def browser_snapshot() -> dict:
        folder = (
            Path(os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir())) / f"bloom-capture-{os.getuid()}"
        )
        if not folder.exists() or folder.is_symlink() or folder.stat().st_uid != os.getuid():
            return {}
        for address in list(folder.glob("browser-*.sock"))[:5]:
            try:
                with socket.socket(socket.AF_UNIX) as client:
                    client.settimeout(2.2)
                    client.connect(str(address))
                    client.sendall(b"capture")
                    raw = bytearray()
                    while len(raw) <= 512000:
                        packet = client.recv(65536)
                        if not packet:
                            break
                        raw.extend(packet)
                    value = json.loads(raw)
                    if value.get("focused") and isinstance(value.get("text"), str) and value["text"].strip():
                        return value
            except (OSError, ValueError):
                continue
        return {}

    data = await asyncio.to_thread(browser_snapshot)
    if data:
        return Observation(
            trigger_id=trigger_id,
            app_bundle_id=str(data.get("app", "browser")),
            window_title=str(data.get("title", ""))[:500],
            selected_text=data["text"][:MAX_TEXT],
            url=str(data.get("url", ""))[:2000] or None,
            captured_at=datetime.now(UTC),
        ), str(data.get("source", "Browser context"))
    try:
        process = await asyncio.create_subprocess_exec(
            "gjs", "-m", str(script), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
        )
        try:
            stdout, _ = await asyncio.wait_for(process.communicate(), 2)
            if process.returncode == 0:
                data = json.loads(stdout)
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
    except (OSError, ValueError, TimeoutError):
        pass
    text = str(data.get("text", ""))[:MAX_TEXT]
    return Observation(
        trigger_id=trigger_id,
        app_bundle_id=str(data.get("app") or "unknown"),
        window_title=str(data.get("title") or "")[:500],
        selected_text=text or None,
        captured_at=datetime.now(UTC),
    ), str(data.get("source", "Desktop accessibility"))


async def read_document(path: Path) -> str:
    path = await asyncio.to_thread(lambda: path.expanduser().resolve(strict=True))
    if not path.is_file() or path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError("Choose a text or PDF file smaller than 10 MB.")
    if path.suffix.lower() in {".txt", ".md"}:
        return (await asyncio.to_thread(path.read_text, encoding="utf-8"))[:MAX_TEXT]
    if path.suffix.lower() != ".pdf":
        raise ValueError("Supported files: .txt, .md and PDFs containing text.")
    process = await asyncio.create_subprocess_exec(
        "pdftotext",
        "-f",
        "1",
        "-l",
        "20",
        str(path),
        "-",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), 5)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    text = stdout.decode("utf-8", errors="replace")[:MAX_TEXT]
    if process.returncode or not text.strip():
        raise ValueError("This PDF contains no readable text. Scanned PDFs require OCR.")
    return text
