# /// script
# requires-python = ">=3.12"
# dependencies = ["zstandard>=0.23"]
# ///
"""Install the official CPU runtime in ignored project data, start it, and pull a local model."""

import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

import zstandard

root = Path(__file__).resolve().parents[2]
data = root / ".bloom"
runtime = data / "runtime"
binary = runtime / "bin/ollama"
model = os.environ.get("BLOOM_MODEL", "qwen2.5:1.5b")
if not binary.exists() or not (runtime / "lib/ollama/llama-server").exists():
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise SystemExit("Install Ollama from https://ollama.com/download, then run ollama pull " + model)
    if shutil.disk_usage(root).free < 1200 * 1024 * 1024:
        raise SystemExit(
            "Free at least 1.2 GB for the CPU runtime and model, or use an existing local Ollama server."
        )
    url = "https://github.com/ollama/ollama/releases/download/v0.40.24/ollama-linux-amd64.tar.zst"
    print("Streaming official Ollama archive; extracting only the CPU runtime.", flush=True)
    with (
        urllib.request.urlopen(url, timeout=60) as response,
        zstandard.ZstdDecompressor().stream_reader(response) as stream,
        tarfile.open(fileobj=stream, mode="r|") as archive,
    ):
        for member in archive:
            name = member.name.removeprefix("./")
            wanted = name == "bin/ollama" or (name.startswith("lib/ollama/") and name.count("/") == 2)
            if not wanted or not (member.isfile() or member.issym()):
                continue
            target = runtime / name
            if not target.resolve().is_relative_to(runtime.resolve()):
                raise SystemExit("Invalid archive path")
            target.parent.mkdir(parents=True, exist_ok=True)
            if member.issym():
                if not (target.parent / member.linkname).resolve().is_relative_to(runtime.resolve()):
                    raise SystemExit("Invalid archive link")
                target.unlink(missing_ok=True)
                target.symlink_to(member.linkname)
                continue
            content = archive.extractfile(member)
            if content:
                partial = target.with_name(target.name + ".partial")
                with partial.open("wb") as output:
                    shutil.copyfileobj(content, output)
                partial.chmod(0o755)
                partial.replace(target)
                print("Installed", name, flush=True)
    if not binary.exists():
        raise SystemExit("The archive contained no CPU executable.")
env = {
    **os.environ,
    "OLLAMA_MODELS": str(data / "models"),
    "OLLAMA_HOST": "127.0.0.1:11434",
    "OLLAMA_NO_CLOUD": "1",
}
try:
    urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2).close()
except OSError:
    with (data / "model.log").open("ab") as log:
        process = subprocess.Popen(  # noqa: S603 -- fixed local executable, no shell
            [sys.executable, str(root / "shell/scripts/model_serve.py")],
            env=env,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    (data / "model.pid").write_text(str(process.pid))
    for _ in range(40):
        try:
            urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1).close()
            break
        except OSError:
            time.sleep(0.5)
    else:
        raise SystemExit("Ollama did not start. See .bloom/model.log")
subprocess.run([str(binary), "pull", model], env=env, check=True)  # noqa: S603 -- fixed local executable
probe = json.dumps(
    {
        "model": model,
        "prompt": "Reply OK",
        "stream": False,
        "keep_alive": 0,
        "options": {"num_predict": 1, "num_ctx": 3072, "num_batch": 32},
    }
).encode()
with urllib.request.urlopen(
    urllib.request.Request(
        "http://127.0.0.1:11434/api/generate", data=probe, headers={"Content-Type": "application/json"}
    ),
    timeout=180,
) as response:
    json.load(response)
print("Local model loaded and ready:", model)
