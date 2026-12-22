from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path

from work.process import run_agent

from . import ROOT
from .telemetry import observed, capture_codex_event

NAME = "codex"
LABEL = "Codex"
STOPS_ON_TIMEOUT = True  # run_agent enforces the workflow\'s agent_timeout_seconds


def check_cli() -> None:
    if shutil.which("codex") is None:
        raise SystemExit("codex CLI not found on PATH")


@observed(NAME, lambda: ROOT)
def run(skill: str, args: str, tail: str, schema: Path, model: str | None,
        background: bool = False) -> tuple[int, dict | None]:
    """One fresh, ephemeral `codex exec`; returns (exit code, structured result)."""
    runtime = ROOT / ".ae-sdlc-runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="result-", suffix=".json", dir=runtime)
    os.close(fd)
    out = Path(name)
    out.unlink(missing_ok=True)
    # SECURITY: the repository/user Codex configuration owns permissions.
    # The bundled project-edit default opens workspace writes and network access;
    # select a stricter profile in .codex/config.toml if desired.
    cmd = [
        "codex", "exec", "--ephemeral", "--json",
        "--output-schema", str(schema),
        "-o", name,
    ]
    if model:
        cmd += ["--model", model]
    cmd.append(f"${skill} {args}\n\n{tail}")
    # Stream event lines without retaining a potentially large transcript; the final
    # structured result still comes exclusively from the output-schema file.
    result = None
    try:
        rc = run_agent(cmd, cwd=ROOT, on_line=capture_codex_event).returncode
        if out.exists():
            try:
                result = json.loads(out.read_text(encoding="utf-8"))
            except Exception:
                result = None
    finally:
        out.unlink(missing_ok=True)
    return rc, result


REQUIRED: list[str] = []
JSON_FILES: list[str] = []


def skill_path(name: str) -> str:
    return f".agents/skills/{name}/SKILL.md"


def extra_checks(R: Path, errors: list[str], warnings: list[str]) -> None:
    pass
