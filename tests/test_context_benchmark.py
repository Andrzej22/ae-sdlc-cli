"""Offline benchmark aggregation must preserve missing data and regressions."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "context_benchmark", Path(__file__).resolve().parents[1] / "tools/context_benchmark.py")
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


def write_case(root, name, tokens, passed, cost=None):
    path = root / name
    (path / "telemetry").mkdir(parents=True)
    (path / "telemetry" / "prepare.json").write_text(json.dumps({
        "input_tokens": tokens, "duration_ms": 100, "provider_reported_cost_usd": cost,
    }))
    (path / "assessment.json").write_text(json.dumps({
        "passed": passed, "first_pass": passed, "required_checks_passed": passed,
        "invariants_passed": True, "scope_ok": True,
    }))


def test_paired_comparison_exposes_quality_regressions_and_missing_metrics(tmp_path):
    baseline, candidate = tmp_path / "baseline", tmp_path / "candidate"
    write_case(baseline, "one", 100, True, 0.2)
    write_case(candidate, "one", 60, False, 0.1)
    write_case(baseline, "two", 200, True)
    write_case(candidate, "two", None, True)
    result = benchmark.compare(benchmark.load_cases(baseline), benchmark.load_cases(candidate))
    assert result["metrics"]["input_tokens"]["median_reduction_pct"] == 40
    assert result["metrics"]["input_tokens"]["missing_pairs"] == 1
    assert result["quality"]["passed"]["regressed_cases"] == ["one"]
    assert result["provider_reported_cost_per_successful_case"] == {"baseline": None, "candidate": None}


def test_benchmark_rejects_unpaired_cases():
    with pytest.raises(ValueError, match="identical"):
        benchmark.compare({"one": {}}, {"two": {}})
