from __future__ import annotations

import json
import shutil
from pathlib import Path

from work.process import run_agent

from . import ROOT
from .telemetry import observed

NAME = "opencode"
LABEL = "opencode"
STOPS_ON_TIMEOUT = True  # run_agent enforces the workflow\'s agent_timeout_seconds


def check_cli() -> None:
    if shutil.which("opencode") is None:
        raise SystemExit("opencode CLI not found on PATH")


def extract_structured(stdout: str) -> dict | None:
    """Parse the last assistant text part from `opencode run --format json`."""
    last_text = None
    for line in stdout.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except Exception:
            continue
        part = event.get("part") or {}
        if event.get("type") == "text" and part.get("type") == "text" and part.get("text"):
            last_text = part["text"]
    if last_text is None:
        return None
    start = last_text.find("{")
    end = last_text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(last_text[start:end + 1])
    except Exception:
        return None


@observed(NAME, lambda: ROOT)
def run(skill: str, args: str, tail: str, schema: Path, model: str | None,
        background: bool = False) -> tuple[int, dict | None]:
    """One fresh headless opencode run of the `skill` command; returns (exit code, structured result)."""
    check_cli()
    prompt = f"{args}\n\n{tail}\n\nOutput schema:\n{schema.read_text(encoding='utf-8')}"
    # SECURITY: permissive headless defaults; the project owns permissions.
    # Configure opencode.json (and the --auto flag here) for stricter execution.
    # Do not overwrite project permissions in background mode.
    cmd = ["opencode", "run", "--command", skill, prompt, "--format", "json", "--auto"]
    if model:
        cmd += ["--model", model]
    proc = run_agent(cmd, cwd=ROOT)
    result = extract_structured(proc.stdout)
    if result is None and proc.returncode != 0:
        return proc.returncode, None
    return proc.returncode, result


REQUIRED: list[str] = []
JSON_FILES = ["opencode.json"]


def skill_path(name: str) -> str:
    return f".opencode/command/{name}.md"


def extra_checks(R: Path, errors: list[str], warnings: list[str]) -> None:
    for name in ["prepare-work", "execute-work", "run-workflow", "work-status"]:
        p = R / skill_path(name)
        if p.exists() and "$ARGUMENTS" not in p.read_text(encoding="utf-8"):
            errors.append(f"command does not pass through $ARGUMENTS: {name}")
