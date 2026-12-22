from __future__ import annotations

import json
import shutil
from pathlib import Path

from work.process import run_agent

from . import ROOT
from .telemetry import observed

NAME = "agy"
LABEL = "Antigravity"
STOPS_ON_TIMEOUT = True  # run_agent enforces the workflow\'s agent_timeout_seconds


def check_cli() -> None:
    if shutil.which("agy") is None:
        raise SystemExit("agy CLI not found on PATH")


@observed(NAME, lambda: ROOT)
def run(skill: str, args: str, tail: str, schema: Path, model: str | None,
        background: bool = False) -> tuple[int, dict | None]:
    """One fresh headless Antigravity CLI run; returns (exit code, structured result)."""
    # SECURITY: permissive headless defaults; the project owns permissions.
    # Remove --dangerously-skip-permissions and configure a stricter provider
    # mode if desired. Use a real isolation boundary for unattended work.
    cmd = [
        "agy", "-p", f"/{skill} {args}\n\n{tail}",
        "--output-format", "json",
        "--json-schema", str(schema),
        "--mode", "accept-edits",
        "--dangerously-skip-permissions",
    ]
    if model:
        cmd += ["--model", model]
    proc = run_agent(cmd, cwd=ROOT)
    try:
        envelope = json.loads(proc.stdout)
    except Exception:
        return proc.returncode, None
    if envelope.get("status") == "ERROR":
        return proc.returncode or 1, None
    return proc.returncode, envelope.get("structured_output")


REQUIRED = ["GEMINI.md"]
JSON_FILES: list[str] = []


def skill_path(name: str) -> str:
    return f".agents/skills/{name}/SKILL.md"


def extra_checks(R: Path, errors: list[str], warnings: list[str]) -> None:
    pass
