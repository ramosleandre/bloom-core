"""Block B on its own: what it keeps, what it hides, what it recognizes, what it remembers.

    uv run python lab/context/bench.py                      # rules only
    uv run python lab/context/bench.py --model laya:322m-multilingual-bf16 --out lab/results/...

Four frozen sets, written by authors who could not see the code. The rules, the questions and the
thresholds were committed before the first run. Each part compares with the simplest alternative.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from bloom.app import habit_first
from bloom.context.local import INTIMATE_QUESTION, KINDS, LocalContext
from bloom.context.memory import Memory
from bloom.context.passages import select
from bloom.context.privacy import find_secrets
from bloom.core.contracts import ActionPlan, ContextBundle, Observation
from bloom.decision.adapters.systemone import SystemOneDecision
from bloom.decision.contextual import ContextualRanker
from bloom.surface.local import CATALOG

DATA = Path("lab/datasets")
LABELS = dict(zip(("message", "meeting", "course", "code", "other"), KINDS.values(), strict=True))
SITES = "https://{}/item/{}"


CUT = "\u27c2"  # splits the fake keys in the file, so that secret scanners do not take them for real


def rows(name: str) -> list[dict[str, Any]]:
    text = (DATA / name).read_text(encoding="utf-8").replace(CUT, "")
    return [json.loads(line) for line in text.split("\n") if line]


def screen(row: dict[str, Any], text: str | None = None, url: str | None = None) -> Observation:
    return Observation(
        trigger_id=uuid4(),
        app_bundle_id=row["app_bundle_id"],
        window_title=row.get("window_title"),
        selected_text=text or row.get("selected_text") or row.get("text"),
        url=url or row.get("url"),
        captured_at=datetime.now(UTC),
    )


def percent(part: float, whole: float) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def percentiles(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    return {f"p{q}": round(ordered[min(len(ordered) - 1, q * len(ordered) // 100)], 1) for q in (50, 95)}


def long_texts() -> dict[str, Any]:
    """Share of the must-read sentences still there after trimming, against keeping the beginning."""
    data = rows("context_long_texts.jsonl")
    needed = sum(len(row["needed"]) for row in data)
    result: dict[str, Any] = {"texts": len(data), "must_read_sentences": needed}
    for budget in (2000, 3200, 4000):
        ours = start = 0
        times: list[float] = []
        for row in data:
            began = time.perf_counter()
            kept = select(row["text"], budget)
            times.append((time.perf_counter() - began) * 1000)
            head = row["text"].encode()[:budget].decode(errors="ignore")
            ours += sum(s in kept for s in row["needed"])
            start += sum(s in head for s in row["needed"])
        result[f"kept_in_{budget}_bytes"] = {
            "best_sentences": percent(ours, needed),
            "beginning_only": percent(start, needed),
            "ms": percentiles(times),
        }
    return result


def secrets(name: str = "context_privacy.jsonl") -> dict[str, Any]:
    """A secret counts as found when the whole value is inside one hidden span."""
    found = missed = false = 0
    misses: list[str] = []
    alarms: list[str] = []
    data = rows(name)
    for row in data:
        spans = [row["text"][s.start : s.end] for s in find_secrets(row["text"])]
        values = [secret["value"] for secret in row["secrets"]]
        for value in values:
            hit = any(value in span for span in spans)
            found, missed = found + hit, missed + (not hit)
            misses += [] if hit else [row["id"]]
        wrong = [s for s in spans if not any(v in s or s in v for v in values)]
        false += len(wrong)
        alarms += [row["id"]] if wrong else []
    return {
        "texts": len(data),
        "secrets": found + missed,
        "recall": percent(found, found + missed),
        "precision": percent(found, found + false),
        "missed_in": misses,
        "false_alarm_in": alarms,
    }


async def live_order(bundle: ContextBundle) -> ActionPlan:
    fragments = [f for f in bundle.fragments if f.source.startswith("device.")]
    return await ContextualRanker().rank(bundle.model_copy(update={"fragments": fragments}), list(CATALOG))


async def situations(model: SystemOneDecision | None) -> dict[str, Any]:
    """Is the text recognized, and does the label improve block A's live menu?"""
    data = rows("context_situations.jsonl")
    right = top1 = top3 = 0
    by_kind: dict[str, list[int]] = {kind: [0, 0] for kind in LABELS}
    times: list[float] = []
    context = LocalContext(model=model, deadline_s=30)
    for row in data:
        began = time.perf_counter()
        bundle = await context.assemble(screen(row), 4000)
        times.append((time.perf_counter() - began) * 1000)
        label = next((f.content for f in bundle.fragments if f.source == "device.kind"), "")
        good = label == LABELS[row["kind"]]
        right += good
        by_kind[row["kind"]][0] += good
        by_kind[row["kind"]][1] += 1
        order = [c.action_id for c in (await live_order(bundle)).candidates]
        top1 += order[0] in row["expected"]
        top3 += bool(set(order[:3]) & set(row["expected"]))
    n = len(data)
    result: dict[str, Any] = {"situations": n, "top1": percent(top1, n), "top3": percent(top3, n)}
    if model:
        result |= {
            "kind_accuracy": percent(right, n),
            "kind_by_type": {k: f"{a}/{b}" for k, (a, b) in by_kind.items()},
            "assemble_ms": percentiles(times),
        }
    return result


async def intimacy(model: SystemOneDecision, name: str) -> dict[str, Any]:
    data = rows(name)
    context = LocalContext(model=model, deadline_s=30)
    caught = false = 0
    wrong: list[str] = []
    for row in data:
        await context.assemble(screen({"app_bundle_id": "user.input", **row}), 4000)
        said = bool(context.seen and context.seen.intimate)
        caught += said and row["intimate"]
        false += said and not row["intimate"]
        wrong += [row["id"]] if said != row["intimate"] else []
    intimate = sum(row["intimate"] for row in data)
    return {
        "set": name,
        "question": INTIMATE_QUESTION.prompt,
        "intimate_texts": intimate,
        "recall": percent(caught, intimate),
        "precision": percent(caught, caught + false),
        "wrong": wrong,
    }


async def label(context: LocalContext, past: dict[str, Any]) -> str:
    """As in real use, the kind of each past text comes from the model, mistakes included."""
    obs = screen(past, past.get("text") or past.get("window_title") or "-")
    bundle = await context.assemble(obs, 4000)
    return next((f.content for f in bundle.fragments if f.source == "device.kind"), "")


async def habits(model: SystemOneDecision | None, name: str) -> dict[str, Any]:
    """Top 1 with an empty memory, then with the user's history, every text labelled by `model`."""
    data = rows(name)
    groups: dict[str, dict[str, int]] = {}
    for row in data:
        now = row["situation"]
        group = groups.setdefault(
            row.get("group") or row["why"].split(":")[0], {"n": 0, "without": 0, "with": 0}
        )
        group["n"] += 1
        with tempfile.TemporaryDirectory() as folder:
            memory = Memory(Path(folder) / "memory.sqlite3")
            for name in ("without", "with"):
                if name == "with":
                    for i, past in enumerate(row["history"]):
                        site = past.get("site")
                        obs = screen(past, "-", SITES.format(site, 100 + i) if site else None)
                        kind = await label(LocalContext(model=model, deadline_s=30), past) if model else ""
                        memory.remember(obs, action_id=past["action_id"], kind=kind)
                context = LocalContext(memory, model, deadline_s=30)
                site = now.get("site")
                obs = screen(now, None, now.get("url") or (SITES.format(site, 999) if site else None))
                bundle = await context.assemble(obs, 4000)
                usual = context.seen.usual if context.seen else ""
                plan = habit_first(await live_order(bundle), list(CATALOG), usual)
                expected = row["expected"] if isinstance(row["expected"], list) else [row["expected"]]
                group[name] += plan.candidates[0].action_id in expected
    groups["all"] = {key: sum(g[key] for g in groups.values()) for key in ("n", "without", "with")}
    return {
        name: {
            "n": g["n"],
            "top1_empty_memory": percent(g["without"], g["n"]),
            "top1_with_memory": percent(g["with"], g["n"]),
        }
        for name, g in groups.items()
    }


async def measure(name: str | None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "long_texts": long_texts(),
        "secrets": secrets(),
        "situations_rules_only": await situations(None),
        "habits_rules_only": await habits(None, "context_habits.jsonl"),
    }
    if name:
        model = SystemOneDecision(name)
        await model.warm()
        result["situations_with_model"] = await situations(model)
        result["intimacy"] = await intimacy(model, "context_privacy.jsonl")
        result["habits_with_model"] = await habits(model, "context_habits.jsonl")
        for name in ("context_privacy.v2.jsonl", "context_habits.v2.jsonl"):
            if (DATA / name).exists():
                result[name] = await (intimacy if "privacy" in name else habits)(model, name)
    for name in ("context_privacy.v2.jsonl", "context_habits.v2.jsonl"):
        if (DATA / name).exists() and "privacy" in name:
            result["secrets_v2"] = secrets(name)
        elif (DATA / name).exists():
            result["habits_rules_only_v2"] = await habits(None, name)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--model", help="a local decision model served by Ollama")
    parser.add_argument("--out", type=Path, help="folder for results.json")
    args = parser.parse_args()
    report = {
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "machine": platform.platform(),
        "model": args.model,
        **asyncio.run(measure(args.model)),
    }
    text = json.dumps(report, indent=2, ensure_ascii=False)
    print(text)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "results.json").write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
