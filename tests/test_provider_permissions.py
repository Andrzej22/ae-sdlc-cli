"""Regression coverage for project-owned permissions; no live agent calls."""
from __future__ import annotations

import importlib
import json
import os
from types import SimpleNamespace

from ae_sdlc import installer


def test_claude_headless_allows_web_tools(project, load_store, monkeypatch):
    claude = importlib.import_module("providers.claude")
    monkeypatch.setattr(claude, "ROOT", project)
    schema = project / ".ae-sdlc/schemas/execute-result.schema.json"
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout=json.dumps({"structured_output": {"status": "COMPLETED"}}))

    monkeypatch.setattr(claude.subprocess, "run", fake_run)
    for background in (False, True):
        assert claude.run("execute-work", "SPEC-001", "", schema, None, background) == (
            0, {"status": "COMPLETED"})
    for cmd in calls:
        assert "--disallowedTools" not in cmd
        assert {"Bash", "WebFetch", "WebSearch"} <= set(cmd)


def test_opencode_background_preserves_project_permission_environment(project, load_store, monkeypatch):
    installer.apply(installer.build_plan(["opencode"], project), project)
    opencode = importlib.import_module("providers.opencode")
    monkeypatch.setattr(opencode, "ROOT", project)
    monkeypatch.setattr(opencode, "check_cli", lambda: None)
    schema = project / ".ae-sdlc/schemas/execute-result.schema.json"
    permission = '{"bash":{"*":"deny"}}'
    monkeypatch.setenv("OPENCODE_PERMISSION", permission)
    seen = []

    def fake_run(cmd, **kwargs):
        env = kwargs.get("env")
        seen.append((os.environ if env is None else env).get("OPENCODE_PERMISSION"))
        event = {"type": "text", "part": {"type": "text", "text": '{"status":"COMPLETED"}'}}
        return SimpleNamespace(returncode=0, stdout=json.dumps(event))

    monkeypatch.setattr(opencode.subprocess, "run", fake_run)
    for background in (False, True):
        assert opencode.run("execute-work", "SPEC-001", "", schema, None, background) == (
            0, {"status": "COMPLETED"})
    assert seen == [permission, permission]
