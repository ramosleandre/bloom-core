"""Local "System 1" model (Laya, or any Jev-style model) through Ollama's /v1/systemone endpoint.

One forward pass, no text generated: a choice among given options, with probabilities. Loopback
only, like the generator: a cloud model behind the local server is refused.
"""

from __future__ import annotations

import contextlib
import time
from typing import Any
from uuid import uuid4

import aiohttp

from bloom.core.contracts import ContextBundle, Decision, Question, Sensitivity
from bloom.decision.adapters.ollama import OllamaGenerator

DEFAULT_MODEL = "laya:322m-multilingual-bf16"


class SystemOneDecision:
    max_sensitivity = Sensitivity.LOCAL_ONLY

    def __init__(self, model_id: str = DEFAULT_MODEL) -> None:
        self.model_id = model_id
        self.endpoint = OllamaGenerator().endpoint  # already checked: loopback, no credentials
        self._local = False

    async def _post(self, client: aiohttp.ClientSession, path: str, body: dict[str, Any]) -> dict[str, Any]:
        async with client.post(self.endpoint + path, json=body, allow_redirects=False) as response:
            if response.status != 200:
                raise RuntimeError(f"{self.model_id} did not answer (HTTP {response.status}).")
            return await response.json()

    async def warm(self) -> None:
        """Load the model ahead of time. If it is missing, the callers go on without it."""
        with contextlib.suppress(Exception):
            await self.decide(
                ContextBundle(request_id=uuid4(), fragments=[], budget_tokens=0),
                Question(id="warm", kind="choice", prompt="Ready?", choices=["yes", "no"]),
            )

    async def decide(self, bundle: ContextBundle, question: Question) -> Decision:
        if question.kind == "choice" and len(question.choices) >= 2:
            asked: dict[str, Any] = {"type": "choice", "criteria": dict.fromkeys(question.choices)}
        elif question.kind == "bool":
            asked = {"type": "noul"}
        else:
            raise ValueError("Ask for a choice among at least two options, or for a yes or no.")
        start = time.perf_counter()
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30), trust_env=False) as client:
            if not self._local:  # before any user context leaves this process
                info = await self._post(client, "/api/show", {"model": self.model_id})
                if (
                    info.get("remote_host")
                    or info.get("remote_model")
                    or "decision" not in (info.get("capabilities") or [])
                ):
                    raise RuntimeError(f"{self.model_id} is not a local decision model.")
                self._local = True
            data = await self._post(
                client,
                "/v1/systemone",
                {
                    "model": self.model_id,
                    "state": "\n".join(f"[{f.source}]\n{f.content}" for f in bundle.fragments) or "-",
                    "questions": {question.id: {**asked, "instructions": question.prompt}},
                    "keep_alive": "10m",  # small, and useless if it has to load before each menu
                },
            )
        answer = data["answers"][question.id]
        if question.kind == "bool":
            probs = {"yes": float(answer["noul"]), "no": 1 - float(answer["noul"])}
        else:
            probs = {c: float(answer["probabilities"].get(c, 0.0)) for c in question.choices}
        best = max(probs, key=lambda c: probs[c])
        return Decision(
            question_id=question.id,
            choice=best,
            probs=probs,
            confidence=probs[best],
            model_id=self.model_id,
            latency_ms=round((time.perf_counter() - start) * 1000),
        )
