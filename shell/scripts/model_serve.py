"""Run project-local inference with a separate Linux memory budget."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
binary = root / ".bloom/runtime/bin/ollama"
if not binary.is_file():
    raise SystemExit("Install the local runtime first: make model-setup")
env = {
    **os.environ,
    "OLLAMA_HOST": "127.0.0.1:11434",
    "OLLAMA_MODELS": str(root / ".bloom/models"),
    "OLLAMA_NO_CLOUD": "1",
    "OLLAMA_MAX_LOADED_MODELS": "1",
    "OLLAMA_NUM_PARALLEL": "1",
    "OLLAMA_KEEP_ALIVE": "0",
}
command = [str(binary), "serve"]
if sys.platform.startswith("linux"):
    systemd = shutil.which("systemd-run")
    if not systemd:
        raise SystemExit("A user systemd session is required for memory-bounded Linux inference.")
    command = [
        systemd,
        "--user",
        "--scope",
        "--collect",
        "--unit=bloom-model",
        "--property=MemoryHigh=1600M",
        "--property=MemoryMax=2G",
        "--property=MemorySwapMax=128M",
        "--property=OOMPolicy=kill",
        *command,
    ]
print("Bloom local inference: one model, one request, immediate unloading; Linux limit 2 GiB.", flush=True)
raise SystemExit(subprocess.run(command, env=env, check=False).returncode)  # noqa: S603
