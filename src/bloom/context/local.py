"""Local-only context with a conservative UTF-8-byte token budget."""

from uuid import uuid4

from bloom.core.contracts import ContextBundle, Fragment, Observation, Sensitivity, Trust


class LocalContext:
    async def assemble(self, obs: Observation, budget_tokens: int) -> ContextBundle:
        remaining = max(0, budget_tokens)
        fragments: list[Fragment] = []
        dropped: list[str] = []
        for source, raw in [
            ("device.selection", obs.selected_text),
            ("device.app", obs.app_bundle_id),
            ("device.window", obs.window_title),
            ("device.url", obs.url),
        ]:
            if not raw:
                continue
            # One budget unit per UTF-8 byte: deliberately conservative, not a tokenizer claim.
            content = raw.encode("utf-8")[:remaining].decode("utf-8", errors="ignore")
            cost = len(content.encode("utf-8"))
            if content:
                fragments.append(
                    Fragment(
                        content=content,
                        source=source,
                        sensitivity=Sensitivity.LOCAL_ONLY,
                        trust=Trust.SYSTEM if source == "device.app" else Trust.UNTRUSTED,
                        cost_tokens=cost,
                    )
                )
                remaining -= cost
            if content != raw:
                dropped.append(source)
        return ContextBundle(
            request_id=uuid4(), fragments=fragments, budget_tokens=budget_tokens, dropped=dropped
        )
