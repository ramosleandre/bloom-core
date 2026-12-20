"""Opt-in actual local-model evaluation on synthetic, non-private French passages."""

import argparse
import asyncio
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from bloom.context.local import LocalContext
from bloom.core.contracts import Observation
from bloom.decision.adapters.ollama import OllamaGenerator
from bloom.surface.reading import prepare_reading, words

CASES = {
    "game": (
        "Hollow Knight est un jeu d'exploration en deux dimensions situé dans le royaume souterrain "
        "d'Hallownest. Le joueur découvre progressivement une carte dont les chemins sont reliés. "
        "Certaines zones restent inaccessibles jusqu'à l'obtention de nouvelles capacités de déplacement. "
        "Les combats contre les ennemis alternent avec des phases de plateforme. Les bancs permettent "
        "de se reposer et servent de points de retour après une défaite. L'article souligne que "
        "l'exploration et l'apprentissage des chemins comptent autant que la difficulté des combats."
    ),
    "attributed-news": (
        "Dans cet exemple fictif, un parti conteste la catégorie électorale que lui a attribuée "
        "le ministère de l'Intérieur. Le ministère affirme que ce classement facilite la présentation "
        "des résultats électoraux. Le parti juge cette étiquette trompeuse et saisit le Conseil d'État. "
        "Dans l'extrait, le juge n'a pas encore rendu sa décision. La journaliste distingue une "
        "catégorie administrative utilisée pour les élections d'une définition scientifique de "
        "l'idéologie du parti. Elle rapporte les arguments des deux parties sans les présenter comme "
        "des faits établis ni prédire la décision du juge."
    ),
    "science": (
        "La photosynthèse se déroule dans les chloroplastes des cellules végétales. La chlorophylle "
        "capte l'énergie lumineuse. Cette énergie permet à la plante de transformer l'eau et le "
        "dioxyde de carbone en glucose. Les racines absorbent l'eau du sol et les feuilles captent "
        "le dioxyde de carbone de l'air. Le glucose sert de source d'énergie et de matière pour "
        "la croissance. De l'oxygène est libéré au cours de ce processus. La lumière fournit donc "
        "l'énergie nécessaire à la fabrication de matière organique."
    ),
}


class RecordingGenerator(OllamaGenerator):
    def __init__(self):
        super().__init__()
        self.attempts: list[str] = []

    async def generate(self, bundle, instruction):
        raw = await super().generate(bundle, instruction)
        self.attempts.append(raw)
        return raw


def content_checks(name: str, action: str, source: str, result: str) -> dict[str, bool]:
    """Limited explicit review gates; these do not replace reading the actual output."""
    checks: dict[str, bool] = {}
    if action == "text.summarize":
        checks["shorter_than_source"] = len(words(result)) <= min(80, int(len(words(source)) * 0.6))
    if action in {"text.summarize", "study.sheet", "study.explain"}:
        body = [line for line in result.splitlines() if line.strip() and not line.startswith("#")]
        passages = [sentence for line in body for sentence in re.split(r"(?<=[.!?])\s+", line)]
        checks["verbatim_facts"] = all(sentence in source for sentence in passages)
        if name == "game":
            checks["retains_subject"] = "Hollow Knight" in result
        if name == "attributed-news":
            checks["preserves_pending_decision"] = "pas encore rendu sa décision" in result
        if name == "science":
            checks["retains_process"] = "photosynthèse" in result.lower()
    if action in {"study.sheet", "study.explain"}:
        checks["connected_sections"] = result.count("## ") >= 2
    if action == "study.quiz":
        quiz = json.loads(result)
        checks["real_options"] = all(
            len(set(q["options"])) == 4 and all(len(option.strip()) >= 2 for option in q["options"])
            for q in quiz["questions"]
        )
        checks["correct_answers_in_source"] = all(
            q["options"][q["answer"]] in q["evidence"] and q["evidence"] in source for q in quiz["questions"]
        )
    return checks


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(".bloom/reading-quality.json"))
    parser.add_argument("--case", choices=CASES)
    parser.add_argument(
        "--action", nargs="+", choices=["text.summarize", "study.sheet", "study.quiz", "study.explain"]
    )
    args = parser.parse_args()
    results = []
    for name, source in CASES.items():
        if args.case and args.case != name:
            continue
        obs = Observation(
            trigger_id=uuid4(),
            app_bundle_id="quality.synthetic",
            selected_text=source,
            captured_at=datetime.now(UTC),
        )
        bundle = await LocalContext().assemble(obs, 4000)
        for action in ["text.summarize", "study.sheet", "study.quiz", "study.explain"]:
            if args.action and action not in args.action:
                continue
            start = datetime.now(UTC)
            generator = RecordingGenerator()
            try:
                text = await prepare_reading(generator, bundle, action, source)
                checks = content_checks(name, action, source, text)
                row = {
                    "case": name,
                    "action": action,
                    "source": source,
                    "result": text,
                    "words": len(words(text)),
                    "format_pass": True,
                    "content_checks": checks,
                    "quality_pass": all(checks.values()),
                }
                print(f"{'PASS' if all(checks.values()) else 'REVIEW'} {name} {action}: {text}", flush=True)
            except Exception as exc:
                row = {"case": name, "action": action, "error": str(exc), "format_pass": False}
                print(f"FAIL {name} {action}: {exc}", flush=True)
            row["seconds"] = round((datetime.now(UTC) - start).total_seconds(), 1)
            row["model_attempts"] = generator.attempts
            results.append(row)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    if not all(r["format_pass"] and r.get("quality_pass", False) for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
