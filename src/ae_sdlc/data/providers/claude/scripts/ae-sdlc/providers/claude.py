from __future__ import annotations

import json
import shutil
from pathlib import Path

from work.process import run_agent

from . import ROOT
from .telemetry import observed, capture_claude

NAME = "claude"
LABEL = "Claude Code"
STOPS_ON_TIMEOUT = True  # run_agent enforces the workflow\'s agent_timeout_seconds
INVOKE = "/{skill}"


def check_cli() -> None:
    if shutil.which("claude") is None:
        raise SystemExit("claude CLI not found on PATH")


@observed(NAME, lambda: ROOT)
def run(skill: str, args: str, tail: str, schema: Path, model: str | None,
        background: bool = False) -> tuple[int, dict | None]:
    """One fresh, non-persisted headless Claude Code run; returns (exit code, structured result)."""
    # SECURITY: permissive headless defaults; the project owns permissions.
    # Narrow --allowedTools and set provider-native deny/ask rules in .claude/settings.json
    # for stricter execution. Use a real isolation boundary for unattended work.
    cmd = [
        "claude", "-p", "--no-session-persistence",
        "--permission-mode", "acceptEdits",
        "--allowedTools", "Bash", "WebFetch", "WebSearch",
        "--output-format", "json",
        "--json-schema", schema.read_text(encoding="utf-8"),
    ]
    if model:
        cmd += ["--model", model]
    cmd.append(f"/{skill} {args}\n\n{tail}")
    proc = run_agent(cmd, cwd=ROOT)
    try:
        envelope = json.loads(proc.stdout)
    except Exception:
        return proc.returncode, None
    capture_claude(envelope)
    if not isinstance(envelope, dict):
        return proc.returncode, None
    if envelope.get("is_error"):
        return proc.returncode or 1, None
    return proc.returncode, envelope.get("structured_output")


REQUIRED = ["CLAUDE.md"]
JSON_FILES = [".claude/settings.json"]


def skill_path(name: str) -> str:
    return f".claude/skills/{name}/SKILL.md"


def extra_checks(R: Path, errors: list[str], warnings: list[str]) -> None:
    pass
