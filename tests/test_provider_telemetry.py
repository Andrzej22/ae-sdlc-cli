"""Telemetry is best-effort, provider-sourced and independent of agent result validation."""
from __future__ import annotations

import json


def test_claude_usage_includes_cache_reads_and_writes(project, load_store):
    from providers.telemetry import capture_claude, observed

    @observed("claude", lambda: project)
    def fake(skill, args, tail, schema, model, background=False):
        capture_claude({
            "usage": {"input_tokens": 12, "cache_read_input_tokens": 30,
                      "cache_creation_input_tokens": 8, "output_tokens": 5},
            "total_cost_usd": 0.02, "num_turns": 3,
        })
        return 0, {"status": "COMPLETED"}

    assert fake("execute-work", "SECRET", "private prompt", project / "schema", None) == (
        0, {"status": "COMPLETED"})
    path = next((project / ".ae-sdlc-runtime/telemetry").glob("*.json"))
    record = json.loads(path.read_text())
    assert record["input_tokens"] == 50
    assert record["uncached_input_tokens"] == 20
    assert record["cached_input_tokens"] == 30
    assert record["output_tokens"] == 5
    assert record["provider_reported_cost_usd"] == 0.02
    assert record["duration_ms"] >= 0
    assert "SECRET" not in path.read_text() and "private prompt" not in path.read_text()


def test_codex_usage_and_missing_usage_do_not_leak_between_runs(project, load_store):
    from providers.telemetry import capture_codex_event, observed

    @observed("codex", lambda: project)
    def fake(skill, args, tail, schema, model, background=False):
        capture_codex_event(args)
        return 1, None

    event = json.dumps({"type": "turn.completed", "usage": {
        "input_tokens": 80, "cached_input_tokens": 50, "output_tokens": 20}})
    assert fake("execute-work", event, "", project / "schema", None) == (1, None)
    assert fake("execute-work", "invalid JSON", "", project / "schema", None) == (1, None)
    records = [json.loads(p.read_text()) for p in (project / ".ae-sdlc-runtime/telemetry").glob("*.json")]
    assert len(records) == 2
    with_usage = next(r for r in records if r["usage_source"])
    without_usage = next(r for r in records if not r["usage_source"])
    assert with_usage["input_tokens"] == 80 and with_usage["uncached_input_tokens"] == 30
    assert without_usage["input_tokens"] is None and without_usage["exit_code"] == 1


def test_bad_agent_status_does_not_mask_result(project, load_store):
    from providers.telemetry import observed

    @observed("fake", lambda: project)
    def fake(skill, args, tail, schema, model, background=False):
        return 0, {"status": {"bad": "status"}}

    assert fake("execute-work", "", "", project / "schema", None) == (0, {"status": {"bad": "status"}})
