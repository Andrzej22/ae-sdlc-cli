"""Compare paired harness experiments using local telemetry and independent assessments.

This offline developer tool never launches agents or modifies projects.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import median

METRICS = ("input_tokens", "uncached_input_tokens", "output_tokens", "duration_ms",
           "provider_reported_cost_usd")
QUALITY = ("passed", "first_pass", "required_checks_passed", "invariants_passed", "scope_ok")


def _number(value):
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def _total(records, metric):
    values = [_number(row.get(metric)) for row in records]
    # Missing usage must not become a zero-cost attempt or an incomplete total.
    return sum(values) if values and all(value is not None for value in values) else None


def load_cases(root: Path) -> dict:
    cases = {}
    for directory in sorted(root.iterdir()):
        if not directory.is_dir():
            continue
        assessment_path = directory / "assessment.json"
        if not assessment_path.is_file():
            raise ValueError(f"Missing independent assessment: {assessment_path}")
        assessment = json.loads(assessment_path.read_text(encoding="utf-8"))
        if not isinstance(assessment, dict) or any(type(assessment.get(key)) is not bool for key in QUALITY):
            raise ValueError(f"Expected boolean assessment fields {QUALITY}: {assessment_path}")
        records = [json.loads(path.read_text(encoding="utf-8"))
                   for path in sorted((directory / "telemetry").glob("*.json"))]
        if not records or any(not isinstance(row, dict) for row in records):
            raise ValueError(f"Missing or invalid run telemetry: {directory}")
        metrics = {metric: _total(records, metric) for metric in METRICS}
        metrics["duplicate_discovery_reads"] = _number(assessment.get("duplicate_discovery_reads"))
        cases[directory.name] = {"assessment": assessment, "metrics": metrics}
    if not cases:
        raise ValueError(f"No benchmark cases: {root}")
    return cases


def _p95(values):
    return sorted(values)[math.ceil(len(values) * 0.95) - 1] if values else None


def compare(baseline: dict, candidate: dict) -> dict:
    if not baseline or baseline.keys() != candidate.keys():
        raise ValueError("Baseline and candidate must contain identical nonempty case IDs")
    keys = sorted(baseline)
    report = {"cases": len(keys), "metrics": {}, "quality": {}}
    for metric in (*METRICS, "duplicate_discovery_reads"):
        pairs = [(baseline[key]["metrics"].get(metric), candidate[key]["metrics"].get(metric)) for key in keys]
        paired = [(left, right) for left, right in pairs if left is not None and right is not None]
        before = [left for left, _ in paired]
        after = [right for _, right in paired]
        a, b = (median(before), median(after)) if paired else (None, None)
        report["metrics"][metric] = {
            "paired_cases": len(paired), "missing_pairs": len(keys) - len(paired),
            "baseline_median": a, "candidate_median": b,
            "median_reduction_pct": round((a - b) / a * 100, 2) if a else None,
            "baseline_p95": _p95(before), "candidate_p95": _p95(after),
        }
    for name in QUALITY:
        report["quality"][name] = {
            "baseline_passes": sum(baseline[key]["assessment"][name] for key in keys),
            "candidate_passes": sum(candidate[key]["assessment"][name] for key in keys),
            "regressed_cases": [key for key in keys if baseline[key]["assessment"][name]
                                and not candidate[key]["assessment"][name]],
        }
    # Cost per successful case includes failed attempts. Only calculate on complete data.
    costs = {}
    for label, cases in (("baseline", baseline), ("candidate", candidate)):
        values = [cases[key]["metrics"].get("provider_reported_cost_usd") for key in keys]
        passed = sum(cases[key]["assessment"]["passed"] for key in keys)
        costs[label] = sum(values) / passed if passed and all(value is not None for value in values) else None
    report["provider_reported_cost_per_successful_case"] = costs
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        result = compare(load_cases(args.baseline), load_cases(args.candidate))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
