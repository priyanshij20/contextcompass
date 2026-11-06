"""Transparent lexical rubrics, not an LLM judge or semantic ground truth."""
from __future__ import annotations

import re

from .schema import Scenario


def groups_match(text: str, groups: list[list[str]]) -> bool:
    return all(any(re.search(pattern, text, re.IGNORECASE) for pattern in group) for group in groups)


def counts(expected, actual) -> dict:
    expected, actual = set(expected), set(actual)
    return {"tp": len(expected & actual), "fp": len(actual - expected), "fn": len(expected - actual)}


def metrics(values: list[dict]) -> dict:
    total = {key: sum(value[key] for value in values) for key in ["tp", "fp", "fn"]}
    tp, fp, fn = total["tp"], total["fp"], total["fn"]
    return {**total, "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None}


def score(scenario: Scenario, prediction: dict) -> dict:
    actual = prediction.get("extraction", [])
    # Maximum one-to-one matching avoids rewarding duplicate or compound outputs
    # repeatedly for the same gold atom. Patterns remain open to human review.
    assigned = {}

    def match(index, seen):
        label = scenario.expected_extraction[index]
        for candidate_index, candidate in enumerate(actual):
            if candidate_index in seen or candidate.get("kind") not in label.kinds:
                continue
            if not groups_match(candidate.get("statement", ""), label.groups):
                continue
            seen.add(candidate_index)
            if candidate_index not in assigned or match(assigned[candidate_index], seen):
                assigned[candidate_index] = index
                return True
        return False

    matched = sum(match(index, set()) for index in range(len(scenario.expected_extraction)))
    result = {"id": scenario.id, "tags": scenario.tags,
              "extraction": {"tp": matched, "fp": len(actual) - matched,
                             "fn": len(scenario.expected_extraction) - matched},
              "drift": counts(scenario.expected_drift, prediction.get("drift", [])),
              "dependencies": counts(scenario.expected_dependencies, prediction.get("dependencies", [])),
              "errors": prediction.get("errors", []), "repair": None}
    if scenario.repair:
        text = prediction.get("repair", "")
        required = [groups_match(text, [group]) for group in scenario.repair.required_groups]
        forbidden = [pattern for pattern in scenario.repair.forbidden_patterns if re.search(pattern, text, re.IGNORECASE)]
        result["repair"] = {"passed": bool(text) and all(required) and not forbidden,
                            "required_groups_met": required, "forbidden_matches": forbidden,
                            "human_review_required": True}
    return result


def summarize(results: list[dict]) -> dict:
    repair = [r["repair"] for r in results if r["repair"] is not None]
    return {"scenarios": len(results),
            **{key: metrics([r[key] for r in results]) for key in ["extraction", "drift", "dependencies"]},
            "scenarios_with_errors": sum(bool(r["errors"]) for r in results),
            "repair_rubric": {"evaluated": len(repair), "passed": sum(r["passed"] for r in repair),
                              "human_review_required": True}}
