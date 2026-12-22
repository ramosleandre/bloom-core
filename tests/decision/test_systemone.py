"""The local decision model adapter: loopback only, local model only, choices with probabilities."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from bloom.core.contracts import ContextBundle, Fragment, Question, Sensitivity, Trust
from bloom.decision.adapters.systemone import SystemOneDecision

BUNDLE = ContextBundle(
    request_id=uuid4(),
    fragments=[
        Fragment(
            content="See you Thursday.",
            source="device.selection",
            sensitivity=Sensitivity.LOCAL_ONLY,
            trust=Trust.UNTRUSTED,
            cost_tokens=17,
        )
    ],
    budget_tokens=100,
)
KIND = Question(id="kind", kind="choice", prompt="What is it?", choices=["a mail", "a lesson"])


class Ollama:
    """A stand-in server. Records what it receives."""

    def __init__(self, **show: Any) -> None:
        self.show = {"capabilities": ["decision"], **show}
        self.received: list[tuple[str, Any]] = []

    async def answer(self, request: web.Request) -> web.Response:
        body = await request.json()
        self.received.append((request.path, body))
        if request.path == "/api/show":
            return web.json_response(self.show)
        ((name, question),) = body["questions"].items()
        if question["type"] == "noul":
            return web.json_response({"answers": {name: {"type": "noul", "noul": 0.8}}})
        return web.json_response(
            {"answers": {name: {"type": "choice", "probabilities": {"a mail": 0.3, "a lesson": 0.7}}}}
        )


@pytest.fixture
async def ollama(monkeypatch: pytest.MonkeyPatch):
    fake = Ollama()
    app = web.Application()
    app.router.add_post("/{path:.*}", fake.answer)
    async with TestServer(app) as server:
        monkeypatch.setenv("BLOOM_OLLAMA_URL", f"http://127.0.0.1:{server.port}")
        yield fake


async def test_a_choice_comes_back_with_its_probabilities(ollama: Ollama) -> None:
    decision = await SystemOneDecision("laya").decide(BUNDLE, KIND)
    assert (decision.choice, decision.confidence) == ("a lesson", 0.7)
    assert decision.probs == {"a mail": 0.3, "a lesson": 0.7}
    path, body = ollama.received[-1]
    assert path == "/v1/systemone" and body["model"] == "laya"
    assert body["state"] == "[device.selection]\nSee you Thursday."
    assert list(body["questions"]["kind"]["criteria"]) == KIND.choices


async def test_a_yes_or_no_question(ollama: Ollama) -> None:
    decision = await SystemOneDecision("laya").decide(
        BUNDLE, Question(id="q", kind="bool", prompt="Is it a mail?")
    )
    assert (decision.choice, decision.confidence) == ("yes", 0.8)


async def test_the_model_is_checked_once_before_any_text_is_sent(ollama: Ollama) -> None:
    model = SystemOneDecision("laya")
    await model.decide(BUNDLE, KIND)
    await model.decide(BUNDLE, KIND)
    assert [path for path, _ in ollama.received] == ["/api/show", "/v1/systemone", "/v1/systemone"]


@pytest.mark.parametrize(
    "show", [{"remote_host": "https://ollama.com"}, {"remote_model": "x"}, {"capabilities": ["completion"]}]
)
async def test_a_cloud_or_unsuitable_model_receives_nothing(ollama: Ollama, show: dict[str, Any]) -> None:
    ollama.show.update(show)
    with pytest.raises(RuntimeError, match="not a local decision model"):
        await SystemOneDecision("laya").decide(BUNDLE, KIND)
    assert [path for path, _ in ollama.received] == ["/api/show"]


def test_only_this_machine_can_be_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BLOOM_OLLAMA_URL", "http://models.example:11434")
    with pytest.raises(ValueError, match="loopback"):
        SystemOneDecision("laya")


async def test_warming_up_never_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BLOOM_OLLAMA_URL", "http://127.0.0.1:9")  # nobody listens there
    await SystemOneDecision("laya").warm()


async def test_an_open_question_is_refused() -> None:
    with pytest.raises(ValueError, match="two options"):
        await SystemOneDecision("laya").decide(BUNDLE, Question(id="q", kind="score", prompt="How much?"))
