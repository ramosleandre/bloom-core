import asyncio
import json
import os
import struct
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "src/bloom/surface/scripts/browser_host.py"


async def test_native_host_captures_only_on_request_and_cleans_socket(tmp_path: Path) -> None:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        str(SCRIPT),
        env={**os.environ, "XDG_RUNTIME_DIR": str(tmp_path)},
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )
    assert process.stdin and process.stdout
    address = tmp_path / f"bloom-capture-{os.getuid()}" / f"browser-{process.pid}.sock"
    try:
        for _ in range(50):
            if address.exists():
                break
            await asyncio.sleep(0.02)
        reader, writer = await asyncio.open_unix_connection(str(address))
        writer.write(b"capture")
        await writer.drain()
        size = struct.unpack("@I", await process.stdout.readexactly(4))[0]
        request = json.loads(await process.stdout.readexactly(size))
        assert request["type"] == "capture"
        result = json.dumps(
            {
                "focused": True,
                "text": "Selected course text",
                "source": "Browser selection",
                "request_id": request["request_id"],
            }
        ).encode()
        stale = json.dumps({"request_id": "old", "text": "stale content"}).encode()
        process.stdin.write(struct.pack("@I", len(stale)) + stale)
        process.stdin.write(struct.pack("@I", len(result)) + result)
        await process.stdin.drain()
        assert json.loads(await asyncio.wait_for(reader.read(), 2))["text"] == "Selected course text"
        writer.close()
        await writer.wait_closed()
    finally:
        process.stdin.close()
        await asyncio.wait_for(process.wait(), 3)
    assert not address.exists()
