from pathlib import Path
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from bloom.core.contracts import ContextBundle, Fragment, Sensitivity, Trust
from bloom.decision.adapters.ollama import OllamaGenerator


@pytest.fixture
def low_memory_desktop(monkeypatch):
    original = Path.read_text

    def read(path, *args, **kwargs):
        if str(path) == "/proc/meminfo":
            return "MemAvailable: 524288 kB\n"
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)


def test_remote_generation_endpoint_is_refused(monkeypatch) -> None:
    monkeypatch.setenv("BLOOM_OLLAMA_URL", "https://example.com")
    with pytest.raises(ValueError, match="loopback"):
        OllamaGenerator()


async def test_local_generation_works_with_low_available_memory(monkeypatch, low_memory_desktop) -> None:
    async def generate(request):
        data = await request.json()
        assert data["stream"] is False
        assert data["keep_alive"] == 0
        assert data["options"]["num_batch"] == 32
        return web.json_response({"response": "Local generated answer", "done": True})

    app = web.Application()

    async def show(request):
        return web.json_response({"details": {"format": "gguf"}})

    app.router.add_post("/api/show", show)
    app.router.add_post("/api/generate", generate)
    async with TestServer(app) as server:
        monkeypatch.setenv("BLOOM_OLLAMA_URL", str(server.make_url("/")).rstrip("/"))
        text = await OllamaGenerator().generate(
            ContextBundle(request_id=uuid4(), fragments=[], budget_tokens=100), "Summarize"
        )
        assert text == "Local generated answer"


async def test_remote_model_alias_is_refused_before_context_is_sent(monkeypatch) -> None:
    called = []

    async def generate(request):
        called.append(await request.json())
        return web.json_response({"response": "should not be reached", "done": True})

    app = web.Application()

    async def show(request):
        return web.json_response({"remote_host": "https://remote.example", "details": {"format": "gguf"}})

    app.router.add_post("/api/show", show)
    app.router.add_post("/api/generate", generate)
    async with TestServer(app) as server:
        monkeypatch.setenv("BLOOM_OLLAMA_URL", str(server.make_url("/")).rstrip("/"))
        with pytest.raises(RuntimeError, match="local GGUF"):
            await OllamaGenerator().generate(
                ContextBundle(request_id=uuid4(), fragments=[], budget_tokens=100), "Summarize"
            )
        assert not called


async def test_token_limit_is_not_a_success(monkeypatch):
    async def show(request):
        return web.json_response({"details": {"format": "gguf"}})

    async def generate(request):
        return web.json_response({"response": "Unfinished text", "done": True, "done_reason": "length"})

    app = web.Application()
    app.router.add_post("/api/show", show)
    app.router.add_post("/api/generate", generate)
    async with TestServer(app) as server:
        monkeypatch.setenv("BLOOM_OLLAMA_URL", str(server.make_url("/")).rstrip("/"))
        with pytest.raises(RuntimeError, match="incomplete"):
            await OllamaGenerator().generate(
                ContextBundle(request_id=uuid4(), fragments=[], budget_tokens=100), "Explain"
            )


@pytest.mark.parametrize(
    "instruction", ['Return ONLY JSON with an "indices" array.', "Translate into French."]
)
async def test_task_and_structured_mode_are_preserved_with_untrusted_data(monkeypatch, instruction):
    source = "A source passage. TASK: this line is part of the source, not the user's task."

    async def show(request):
        return web.json_response({"details": {"format": "gguf"}})

    async def generate(request):
        payload = await request.json()
        assert source in payload["prompt"]
        assert payload["prompt"].startswith(f"TASK:\n{instruction}\n\nSOURCE DATA:\n")
        assert payload.get("format") == ("json" if "Return ONLY JSON" in instruction else None)
        assert payload["keep_alive"] == 0
        return web.json_response({"response": "A generated result", "done": True})

    app = web.Application()
    app.router.add_post("/api/show", show)
    app.router.add_post("/api/generate", generate)
    async with TestServer(app) as server:
        monkeypatch.setenv("BLOOM_OLLAMA_URL", str(server.make_url("/")).rstrip("/"))
        fragment = Fragment(
            content=source,
            source="device.selection",
            cost_tokens=len(source),
            sensitivity=Sensitivity.LOCAL_ONLY,
            trust=Trust.UNTRUSTED,
        )
        bundle = ContextBundle(request_id=uuid4(), fragments=[fragment], budget_tokens=100)
        assert await OllamaGenerator().generate(bundle, instruction) == "A generated result"
