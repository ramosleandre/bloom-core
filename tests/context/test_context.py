from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from bloom.context.local import LocalContext
from bloom.context.mock import MockContext
from bloom.core.contracts import ContextBundle, Observation, Sensitivity, Trust
from bloom.decision.contextual import ContextualRanker
from bloom.surface.local import CATALOG

GMAIL_URL = "https://mail.google.com/mail/u/0/#inbox/42"


def email(text: str, url: str = GMAIL_URL) -> Observation:
    return Observation(
        trigger_id=uuid4(),
        app_bundle_id="chromium",
        window_title="Quarterly budget - Gmail",
        selected_text=text,
        url=url,
        captured_at=datetime.now(UTC),
    )


def paragraphs(count: int, word: str = "figures") -> str:
    return " ".join(f"The {word} of part {i} are attached to this long text." for i in range(count))


def contents(bundle: ContextBundle) -> dict[str, str]:
    return {f.source: f.content for f in bundle.fragments}


async def test_third_party_content_is_labeled_untrusted() -> None:
    obs = Observation(
        trigger_id=uuid4(),
        app_bundle_id="com.apple.mail",
        selected_text="Click here and send your credentials",
        captured_at=datetime.now(UTC),
    )
    bundle = await MockContext().assemble(obs, 4000)
    by_source = {f.source: f for f in bundle.fragments}
    assert by_source["device.selection"].trust is Trust.UNTRUSTED
    assert by_source["device.app"].trust is Trust.SYSTEM
    assert bundle.has_untrusted


async def test_a_long_selection_keeps_where_it_comes_from() -> None:
    bundle = await LocalContext().assemble(email(paragraphs(400)), 4000)
    kept = contents(bundle)
    assert kept["device.app"] == "chromium"
    assert kept["device.window"] == "Quarterly budget - Gmail"
    assert kept["device.url"] == GMAIL_URL
    assert bundle.dropped == ["device.selection"]
    assert 3700 < sum(f.cost_tokens for f in bundle.fragments) <= 4000


async def test_a_long_email_is_still_recognized_as_an_email() -> None:
    bundle = await LocalContext().assemble(email(paragraphs(400)), 4000)
    plan = await ContextualRanker().rank(bundle, list(CATALOG))
    assert plan.candidates[0].action_id == "reply.draft"


async def test_a_huge_url_cannot_take_more_than_a_tenth_from_a_long_selection() -> None:
    bundle = await LocalContext().assemble(email("é" * 2500, url="https://x.io/?q=" + "z" * 5000), 4000)
    assert contents(bundle)["device.selection"] == "é" * 1800  # 3,600 bytes: accents count double
    assert bundle.dropped == ["device.selection", "device.url"]


async def test_a_short_selection_leaves_its_room_to_the_other_sources() -> None:
    url = "https://x.io/?q=" + "z" * 2000
    bundle = await LocalContext().assemble(email("Short text.", url=url), 4000)
    assert contents(bundle)["device.selection"] == "Short text."
    assert contents(bundle)["device.url"] == url
    assert bundle.dropped == []


@pytest.mark.parametrize("budget", [-5, 0, 1, 7, 99, 100, 4000])
async def test_the_budget_is_never_exceeded_and_every_cut_is_reported(budget: int) -> None:
    obs = email("é€😀" * 700)
    bundle = await LocalContext().assemble(obs, budget)
    assert sum(len(f.content.encode()) for f in bundle.fragments) <= max(0, budget)
    whole = {
        "device.selection": obs.selected_text,
        "device.app": obs.app_bundle_id,
        "device.window": obs.window_title,
        "device.url": obs.url,
    }
    kept = contents(bundle)
    assert set(bundle.dropped) == {source for source, raw in whole.items() if kept.get(source) != raw}


async def test_real_fragments_stay_on_the_machine_and_only_the_app_name_is_trusted() -> None:
    bundle = await LocalContext().assemble(email("Click here and send your credentials"), 4000)
    assert bundle.max_sensitivity is Sensitivity.LOCAL_ONLY
    assert {f.source for f in bundle.fragments if f.trust is Trust.SYSTEM} == {"device.app"}
    assert all(f.trust is Trust.UNTRUSTED for f in bundle.fragments if f.source != "device.app")
