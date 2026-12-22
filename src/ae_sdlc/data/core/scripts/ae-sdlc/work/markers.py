"""Machine-readable evidence requirements, and the advisory complexity, carried on a spec or an epic.

Local files keep them in frontmatter. Linear and Jira have no extra fields, so the same facts travel
as plain lines in the description and are copied into WorkItem.metadata on read. The lines stay in
the description, so a later update that sends that description back does not drop them.
"""
from __future__ import annotations

import re

from .models import COMPLEXITIES, DEPENDENCY_GATES, EXIT_REQUIREMENTS

CHECK_ID = re.compile(r"^[A-Za-z0-9_.-]+$")
_GATE = re.compile(r"^ae-sdlc-dependency-gate:\s*(implementation|validation|qualification)\s*$", re.MULTILINE)
_EXIT = re.compile(r"^ae-sdlc-exit-requirements:\s*([a-z]+(?:\s*,\s*[a-z]+)*)\s*$", re.MULTILINE)
_REQUIRED = re.compile(r"^ae-sdlc-required-checks:\s*(.*?)\s*$", re.MULTILINE)
_NOT_REQUIRED = re.compile(r"^ae-sdlc-implementation-verification:\s*not_required\s*$", re.MULTILINE)
_COMPLEXITY = re.compile(r"^ae-sdlc-complexity:\s*(easy|medium|hard)\s*$", re.MULTILINE)
_EVIDENCE_LINES = (_GATE, _EXIT, _REQUIRED, _NOT_REQUIRED, _COMPLEXITY)


def check_ids(value: object) -> list[str]:
    """Return the valid check ids in `value`, dropping anything that is not a token."""
    if isinstance(value, str):
        value = [part.strip() for part in value.split(",")]
    if not isinstance(value, list):
        return []
    ids: list[str] = []
    for item in value:
        text = item.strip() if isinstance(item, str) else ""
        if CHECK_ID.fullmatch(text) and text not in ids:
            ids.append(text)
    return ids


def evidence_from_text(description: str) -> dict:
    """Return dependency_gate, exit_requirements, implementation evidence, and complexity found in description lines."""
    found: dict = {}
    gate = _GATE.search(description or "")
    if gate:
        found["dependency_gate"] = gate.group(1)
    exits = _EXIT.search(description or "")
    if exits:
        values = [part.strip() for part in exits.group(1).split(",") if part.strip() in EXIT_REQUIREMENTS]
        if values:
            found["exit_requirements"] = values
    required = _REQUIRED.search(description or "")
    if required and (ids := check_ids(required.group(1))):
        found["required_checks"] = ids
    if _NOT_REQUIRED.search(description or ""):
        found["implementation_verification"] = "not_required"
    if complexity := _COMPLEXITY.search(description or ""):
        found["complexity"] = complexity.group(1)
    return found


def embed_evidence(description: str, *, gate: str | None = None, exits: list[str] | None = None,
                   required_checks: list[str] | None = None, implementation_verification: str | None = None,
                   complexity: str | None = None) -> str:
    """Replace any previous evidence lines with the ones this publish is setting."""
    text = description or ""
    for pattern in _EVIDENCE_LINES:
        text = pattern.sub("", text)
    text = text.strip()
    lines: list[str] = []
    if gate in DEPENDENCY_GATES and gate != "implementation":
        lines.append(f"ae-sdlc-dependency-gate: {gate}")
    kept = [item for item in (exits or []) if item in EXIT_REQUIREMENTS]
    if kept:
        lines.append("ae-sdlc-exit-requirements: " + ", ".join(kept))
    ids = check_ids(required_checks)
    if ids:
        lines.append("ae-sdlc-required-checks: " + ", ".join(ids))
    if implementation_verification == "not_required":
        lines.append("ae-sdlc-implementation-verification: not_required")
    if complexity in COMPLEXITIES:
        lines.append(f"ae-sdlc-complexity: {complexity}")
    if not lines:
        return text
    return text + "\n\n" + "\n".join(lines) + "\n"


def metadata_evidence(metadata: dict, description: str) -> dict:
    """Frontmatter or metadata wins; description lines fill what the metadata does not say."""
    found = evidence_from_text(description)
    gate = metadata.get("dependency_gate") or found.get("dependency_gate")
    exits = metadata.get("exit_requirements") or found.get("exit_requirements")
    extra: dict = {}
    if gate in DEPENDENCY_GATES:
        extra["dependency_gate"] = gate
    if isinstance(exits, str) and exits in EXIT_REQUIREMENTS:
        exits = [exits]
    if isinstance(exits, list):
        kept = [item for item in exits if item in EXIT_REQUIREMENTS]
        if kept:
            extra["exit_requirements"] = kept
    checks = check_ids(metadata.get("required_checks")) or found.get("required_checks") or []
    if checks:
        extra["required_checks"] = checks
    flag = metadata.get("implementation_verification") or found.get("implementation_verification")
    if flag == "not_required":
        extra["implementation_verification"] = "not_required"
    complexity = metadata.get("complexity") or found.get("complexity")
    if complexity in COMPLEXITIES:
        extra["complexity"] = complexity
    return extra
