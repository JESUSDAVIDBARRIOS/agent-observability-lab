"""Tiny golden dataset and repeatable result comparison."""

from __future__ import annotations

import json
from importlib.resources import files

from incident_triage.agent import triage


DATASET = files("incident_triage").joinpath("data", "incidents.json")


def evaluate() -> tuple[list[dict[str, object]], float]:
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    results = []
    for case in cases:
        actual = triage(case["input"], mode="demo")["answer"]
        passed = actual == case["expected"]
        results.append({"id": case["id"], "expected": case["expected"], "actual": actual, "passed": passed})
    score = sum(bool(row["passed"]) for row in results) / len(results) if results else 0.0
    return results, score
