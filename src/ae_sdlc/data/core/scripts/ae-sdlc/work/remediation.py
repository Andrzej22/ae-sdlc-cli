"""Persisted remediation counts. A new workflow run or an explicit requeue does not clear them."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .config import atomic_write
from .verification_policy import (
    DEFAULT_IMPLEMENTATION_ROUNDS,
    DEFAULT_LIVE_ROUNDS,
    load_policy,
)

_STAGES = frozenset({"implementation", "validation", "qualification"})


class RemediationBudget:
    """One JSON file per spec or checkpoint, under `.ae-sdlc-runtime/remediation/`."""

    def __init__(self, root: Path):
        self.root = root
        self.directory = root / ".ae-sdlc-runtime" / "remediation"

    def _path(self, key: str) -> Path:
        return self.directory / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', key)}.json"

    def load(self, key: str) -> dict:
        try:
            data = json.loads(self._path(key).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def used(self, key: str, stage: str) -> int:
        value = self.load(key).get(stage, 0)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return 0
        return value

    def add(self, key: str, stage: str, rounds: int, ceiling: int) -> int:
        """Add rounds without passing the ceiling. The stored total never shrinks."""
        if stage not in _STAGES or rounds < 0 or ceiling < 0:
            raise ValueError(f"invalid remediation update: {stage} {rounds} {ceiling}")
        data = self.load(key)
        current = self.used(key, stage)
        updated = min(ceiling, current + rounds)
        data[stage] = updated
        atomic_write(self._path(key), json.dumps(data, indent=2) + "\n", 0o644)
        return updated


def implementation_limits(root: Path) -> tuple[int, int]:
    """Return (fix-cycle ceiling, live-cycle ceiling). An untrusted file keeps the defaults."""
    policy = load_policy(root)
    if not policy.valid:
        return DEFAULT_IMPLEMENTATION_ROUNDS, DEFAULT_LIVE_ROUNDS
    limits = policy.implementation
    return limits.max_remediation_rounds, limits.max_live_remediation_rounds


def implementation_budget(root: Path, work_id: str) -> dict:
    """What `work start` tells the session. Remaining is the ceiling minus rounds already recorded."""
    ceiling, live = implementation_limits(root)
    used = RemediationBudget(root).used(work_id, "implementation")
    return {
        "implementation_remaining": max(0, ceiling - used),
        "implementation_used": used,
        "max_remediation_rounds": ceiling,
        "max_live_remediation_rounds": live,
    }


def record_implementation_rounds(root: Path, work_id: str, result: dict) -> int | None:
    """Add `remediation_rounds_used` from a finished result. Zero and an absent field write nothing."""
    rounds = result.get("remediation_rounds_used")
    if rounds is None:
        return None
    if isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 0:
        return None
    if rounds == 0:
        return 0
    ceiling, _live = implementation_limits(root)
    return RemediationBudget(root).add(work_id, "implementation", rounds, ceiling)
