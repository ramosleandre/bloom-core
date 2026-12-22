"""Shared by all tests: none may read or write the audit and the memory of the person running them."""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def own_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BLOOM_AUDIT_PATH", str(tmp_path / "audit.jsonl"))  # the memory sits next to it
    monkeypatch.setenv("BLOOM_SYSTEM1_MODEL", "")  # no call to a model that may be running here
