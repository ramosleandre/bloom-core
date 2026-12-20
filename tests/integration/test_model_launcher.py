"""The project launcher must not gate low-memory desktops before starting the runtime."""

import runpy
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "shell/scripts/model_serve.py"


def test_launcher_starts_bounded_runtime_even_with_low_available_ram(monkeypatch):
    original_read = Path.read_text
    original_is_file = Path.is_file

    def read(path, *args, **kwargs):
        if str(path) == "/proc/meminfo":
            return "MemAvailable: 524288 kB\n"
        return original_read(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    monkeypatch.setattr(
        Path, "is_file", lambda path: True if str(path).endswith("/bin/ollama") else original_is_file(path)
    )
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/systemd-run")
    calls = []

    def launch(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", launch)
    with pytest.raises(SystemExit) as result:
        runpy.run_path(str(SCRIPT), run_name="__main__")
    assert result.value.code == 0
    assert len(calls) == 1
    command, options = calls[0]
    assert command[-1] == "serve"
    assert "--property=MemoryMax=2G" in command
    assert options["env"]["OLLAMA_MAX_LOADED_MODELS"] == "1"
    assert options["env"]["OLLAMA_NUM_PARALLEL"] == "1"
