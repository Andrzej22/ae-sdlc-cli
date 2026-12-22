"""Agent usage for the run report, taken from adapter telemetry. A metric a provider did not report is null, not zero."""
from __future__ import annotations

_METRICS = ("duration_ms", "input_tokens", "uncached_input_tokens", "cached_input_tokens", "output_tokens",
            "provider_reported_cost_usd")


def run_usage(record: dict | None, provider: str, model: str | None) -> dict:
    """One agent run. `telemetry` names the full record under .ae-sdlc-runtime/telemetry/."""
    record = record or {}
    return {"provider": provider, "requested_model": model, "telemetry": record.get("run_id"),
            "turns": record.get("turns"), **{metric: record.get(metric) for metric in _METRICS}}


def total_usage(runs: list[dict]) -> dict:
    """Sum what is known. `incomplete` names the metrics some run did not report, so those sums are a lower bound."""
    totals: dict = {"agent_runs": len(runs)}
    incomplete = []
    for metric in _METRICS:
        known = [run[metric] for run in runs if run[metric] is not None]
        totals[metric] = round(sum(known), 6) if known else None
        if len(known) < len(runs):
            incomplete.append(metric)
    totals["incomplete"] = incomplete
    return totals
