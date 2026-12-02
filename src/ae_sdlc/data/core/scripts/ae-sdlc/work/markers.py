"""Machine-readable evidence requirements carried on a spec or an epic.

Local files keep them in frontmatter. Linear and Jira have no extra fields, so the same facts travel
as plain lines in the description and are copied into WorkItem.metadata on read. The lines stay in
the description, so a later update that sends that description back does not drop them.
"""
from __future__ import annotations

import re

from .models import DEPENDENCY_GATES, EXIT_REQUIREMENTS

_GATE = re.compile(r"^ae-sdlc-dependency-gate:\s*(implementation|validation|qualification)\s*$", re.MULTILINE)
_EXIT = re.compile(r"^ae-sdlc-exit-requirements:\s*([a-z]+(?:\s*,\s*[a-z]+)*)\s*$", re.MULTILINE)


def evidence_from_text(description: str) -> dict:
    """Return dependency_gate and exit_requirements found in description lines."""
    found: dict = {}
    gate = _GATE.search(description or "")
    if gate:
        found["dependency_gate"] = gate.group(1)
    exits = _EXIT.search(description or "")
    if exits:
        values = [part.strip() for part in exits.group(1).split(",") if part.strip() in EXIT_REQUIREMENTS]
        if values:
            found["exit_requirements"] = values
    return found


def embed_evidence(description: str, *, gate: str | None = None, exits: list[str] | None = None) -> str:
    """Replace any previous evidence lines with the ones this publish is setting."""
    text = _GATE.sub("", description or "")
    text = _EXIT.sub("", text).strip()
    lines: list[str] = []
    if gate in DEPENDENCY_GATES and gate != "implementation":
        lines.append(f"ae-sdlc-dependency-gate: {gate}")
    kept = [item for item in (exits or []) if item in EXIT_REQUIREMENTS]
    if kept:
        lines.append("ae-sdlc-exit-requirements: " + ", ".join(kept))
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
    return extra
