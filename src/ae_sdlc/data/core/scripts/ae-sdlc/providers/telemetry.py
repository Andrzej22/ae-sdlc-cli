"""Best-effort local adapter telemetry; never store prompt, tool output or source text."""
from __future__ import annotations

import json
import math
import re
import sys
import time
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from work.config import atomic_write

_usage: ContextVar[dict | None] = ContextVar("provider_usage", default=None)
_last_record: dict | None = None


def _remember(record: dict) -> None:
    global _last_record
    _last_record = record


def take_last_record() -> dict | None:
    """Return the record of the latest adapter run once, so that a run without one never reports another's usage."""
    global _last_record
    record, _last_record = _last_record, None
    return record


def count(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _money(value: object) -> float | None:
    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
        return float(value)
    return None


def capture_claude(envelope: object) -> None:
    if not isinstance(envelope, dict):
        return
    usage = envelope.get("usage")
    if not isinstance(usage, dict):
        usage = {}
    uncached = count(usage.get("input_tokens"))
    cached = count(usage.get("cache_read_input_tokens"))
    written = count(usage.get("cache_creation_input_tokens"))
    total = None if None in (uncached, cached, written) else uncached + cached + written
    _usage.set({
        "usage_source": "claude_result",
        "input_tokens": total,
        "uncached_input_tokens": None if None in (uncached, written) else uncached + written,
        "cached_input_tokens": cached,
        "cache_creation_input_tokens": written,
        "output_tokens": count(usage.get("output_tokens")),
        "provider_reported_cost_usd": _money(envelope.get("total_cost_usd")),
        "turns": count(envelope.get("num_turns")),
    })


def capture_codex_event(line: str) -> None:
    """A fresh codex exec has one turn.completed event with turn-level usage."""
    try:
        event = json.loads(line)
    except (ValueError, TypeError):
        return
    if not isinstance(event, dict) or event.get("type") != "turn.completed":
        return
    usage = event.get("usage")
    if not isinstance(usage, dict):
        return
    total = count(usage.get("input_tokens"))
    cached = count(usage.get("cached_input_tokens"))
    _usage.set({
        "usage_source": "codex_turn_completed",
        "input_tokens": total,
        "cached_input_tokens": cached,
        "uncached_input_tokens": total - cached if total is not None and cached is not None and cached <= total else None,
        "output_tokens": count(usage.get("output_tokens")),
        "turns": 1,
    })


def observed(provider: str, root):
    """Keep the existing adapter return contract; emit one local record even on failure."""
    def decorate(run):
        @wraps(run)
        def wrapped(skill, args, tail, schema, model, background=False):
            token = _usage.set(None)
            start = time.monotonic()
            stamp = datetime.now(timezone.utc).isoformat()
            run_id = uuid.uuid4().hex
            rc = None
            status = None
            refs: list[str] = []
            if skill == "execute-work" and all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*-\d+", ref)
                                               for ref in args.split()):
                refs = args.split()
            try:
                rc, result = run(skill, args, tail, schema, model, background)
                if isinstance(result, dict):
                    candidate = result.get("status")
                    if isinstance(candidate, str) and candidate in {"READY", "COMPLETED", "PARTIAL", "BLOCKED", "FAILED", "NEEDS_INPUT"}:
                        status = candidate
                    if skill == "prepare-work" and isinstance(result.get("ready_specs"), list):
                        refs = [ref for ref in result["ready_specs"] if isinstance(ref, str)
                                and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*-\d+", ref)]
                return rc, result
            finally:
                record = {
                    "schema_version": 1, "run_id": run_id, "started_at": stamp,
                    "provider": provider, "skill": skill, "requested_model": model,
                    "background": background, "duration_ms": round((time.monotonic() - start) * 1000),
                    "exit_code": rc, "reported_status": status, "work_refs": refs,
                    "args_chars": len(args), "tail_chars": len(tail),
                    "usage_source": None, "input_tokens": None, "cached_input_tokens": None,
                    "cache_creation_input_tokens": None, "uncached_input_tokens": None,
                    "output_tokens": None, "provider_reported_cost_usd": None, "turns": None,
                    "tool_calls": None, "files_read": None,
                }
                record.update(_usage.get() or {})
                _usage.reset(token)
                _remember(record)
                try:
                    directory = Path(root()) / ".ae-sdlc-runtime" / "telemetry"
                    directory.mkdir(parents=True, exist_ok=True)
                    atomic_write(directory / f"{run_id}.json", json.dumps(record, indent=2) + "\n", 0o600)
                except OSError:
                    print("ae-sdlc: could not save run telemetry", file=sys.stderr)
        return wrapped
    return decorate
