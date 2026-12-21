"""Local-only context with a conservative UTF-8-byte token budget."""

from uuid import uuid4

from bloom.core.contracts import ContextBundle, Fragment, Observation, Sensitivity, Trust


def _fit(sources: list[tuple[str, str | None]], budget: int) -> tuple[list[Fragment], list[str]]:
    """Label the sources in order until the budget is spent. Also returns the names of those cut."""
    fragments: list[Fragment] = []
    dropped: list[str] = []
    for source, raw in sources:
        if not raw:
            continue
        # One budget unit per UTF-8 byte: deliberately conservative, not a tokenizer claim.
        content = raw.encode("utf-8")[:budget].decode("utf-8", errors="ignore")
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
            budget -= cost
        if content != raw:
            dropped.append(source)
    return fragments, dropped


class LocalContext:
    async def assemble(self, obs: Observation, budget_tokens: int) -> ContextBundle:
        budget = max(0, budget_tokens)
        selection_size = len((obs.selected_text or "").encode("utf-8"))
        # Served first, so that a long text cannot evict where it comes from: without the title and
        # the URL, a long email is no longer recognized as one. A tenth of the budget is guaranteed,
        # plus whatever a short text leaves free.
        origin, origin_cut = _fit(
            [
                ("device.app", obs.app_bundle_id),
                ("device.window", obs.window_title),
                ("device.url", obs.url),
            ],
            max(budget // 10, budget - selection_size),
        )
        selection, selection_cut = _fit(
            [("device.selection", obs.selected_text)],
            budget - sum(f.cost_tokens for f in origin),
        )
        return ContextBundle(
            request_id=uuid4(),
            fragments=[*selection, *origin],
            budget_tokens=budget_tokens,
            dropped=[*selection_cut, *origin_cut],
        )
