#!/usr/bin/env python3
"""Native messaging host: a private Unix socket, on-demand capture, no background page scraping."""

import json
import os
import selectors
import socket
import struct
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4


def directory() -> Path:
    return Path(os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir())) / f"bloom-capture-{os.getuid()}"


def main() -> None:
    folder = directory()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.stat().st_uid != os.getuid() or folder.is_symlink():
        raise SystemExit("Unsafe capture directory")
    folder.chmod(0o700)
    address = folder / f"browser-{os.getpid()}.sock"
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(address))
    server.listen(2)
    selector = selectors.DefaultSelector()
    selector.register(server, selectors.EVENT_READ)
    selector.register(sys.stdin.buffer, selectors.EVENT_READ)
    incoming = bytearray()
    pending = None
    deadline = 0.0
    expected = ""
    try:
        while True:
            for key, _ in selector.select(timeout=0.2):
                if key.fileobj is server:
                    client, _ = server.accept()
                    if pending is not None:
                        client.close()
                        continue
                    client.settimeout(1)
                    if client.recv(16) != b"capture":
                        client.close()
                        continue
                    pending = client
                    deadline = time.monotonic() + 2
                    expected = uuid4().hex
                    request = json.dumps({"type": "capture", "request_id": expected}).encode()
                    sys.stdout.buffer.write(struct.pack("@I", len(request)) + request)
                    sys.stdout.buffer.flush()
                else:
                    data = os.read(sys.stdin.fileno(), 65536)
                    if not data:
                        return
                    incoming.extend(data)
                    while len(incoming) >= 4:
                        size = struct.unpack("@I", incoming[:4])[0]
                        if size > 512000:
                            return
                        if len(incoming) < size + 4:
                            break
                        packet = bytes(incoming[4 : 4 + size])
                        del incoming[: 4 + size]
                        if pending is not None:
                            try:
                                value = json.loads(packet)
                                if value.get("request_id") != expected:
                                    continue
                                pending.sendall(packet)
                            except (OSError, ValueError):
                                pass
                            pending.close()
                            pending = None
            if pending is not None and time.monotonic() > deadline:
                pending.close()
                pending = None
    finally:
        if pending is not None:
            pending.close()
        server.close()
        address.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
