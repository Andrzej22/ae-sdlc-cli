"""Unattended runs end on time, survive a signal, commit accepted work on request and report usage.

These start real processes: a fake `claude` on PATH stands in for the agent CLI.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from ae_sdlc import installer
from ae_sdlc.work import process
from ae_sdlc.work.usage import run_usage, total_usage
from conftest import write_spec

RESULT = {"status": "COMPLETED", "work_items": [], "changed_files": [], "command_run": None, "blockers": [],
          "summary": "added it", "comments": []}
ENVELOPE = {"structured_output": RESULT, "total_cost_usd": 0.25, "num_turns": 2,
            "usage": {"input_tokens": 10, "cache_read_input_tokens": 5, "cache_creation_input_tokens": 1, "output_tokens": 7}}
DONE = f"print({json.dumps(json.dumps(ENVELOPE))})"
WRITE = "import re; open(re.search(r'SPEC-\\d+', sys.argv[-1])[0] + '.txt', 'w').write('x')"


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    stat = Path(f"/proc/{pid}/stat")
    return not (stat.exists() and stat.read_text().rsplit(")", 1)[1].split()[0] == "Z")


def wait_for(condition, seconds: float = 15):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if value := condition():
            return value
        time.sleep(0.05)
    raise AssertionError("condition not met in time")


class Rig:
    def __init__(self, tmp_path: Path, monkeypatch):
        self.root = tmp_path / "project"
        self.root.mkdir()
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        installer.apply(installer.build_plan(["claude"], self.root), self.root)
        for name, value in {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
                            "GIT_COMMITTER_EMAIL": "t@example.com", "PYTHONDONTWRITEBYTECODE": "1",
                            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}.items():
            monkeypatch.setenv(name, value)
        git(self.root, "init", "-q", "-b", "work")

    def agent(self, *lines: str) -> None:
        path = self.bin / "claude"
        path.write_text("\n".join([f"#!{sys.executable}", "import os, subprocess, sys, time", *lines]) + "\n")
        path.chmod(0o755)

    def configure(self, old: str, new: str) -> None:
        path = self.root / ".ae-sdlc" / "workflows" / "nightly.toml"
        text = path.read_text()
        assert old in text
        path.write_text(text.replace(old, new))

    def commit_all(self) -> None:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "init")

    def start(self, scope: str) -> subprocess.Popen:
        """The installed command, as a user runs it: it starts ./ae-sdlc, which starts the agent."""
        return subprocess.Popen([sys.executable, "-m", "ae_sdlc.cli", "workflow", "nightly", scope], cwd=self.root,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
                                env={**os.environ, "PYTHONPATH": str(Path(installer.__file__).parents[1])})

    def run(self, scope: str) -> subprocess.CompletedProcess:
        proc = self.start(scope)
        out, err = proc.communicate(timeout=60)
        return subprocess.CompletedProcess(proc.args, proc.returncode, out, err)

    def report(self) -> dict:
        newest = max((self.root / ".ae-sdlc-runtime" / "runs").glob("*/report.json"), key=lambda p: p.stat().st_mtime_ns)
        return json.loads(newest.read_text())

    def spec(self, spec_id: str) -> str:
        return next((self.root / "docs" / "product").rglob(f"{spec_id}.md")).read_text()


@pytest.fixture
def rig(tmp_path, monkeypatch) -> Rig:
    return Rig(tmp_path, monkeypatch)


# --- agent processes -----------------------------------------------------------------------------------------


def python(code: str) -> list[str]:
    return [sys.executable, "-c", f"import os, signal, subprocess, sys, time\n{code}"]


def test_output_and_exit_code_are_returned(tmp_path):
    done = process.run_agent(python("print('é' * 100000); sys.exit(3)"), tmp_path)
    assert (done.returncode, done.stdout) == (3, "é" * 100000 + "\n")


def test_lines_are_streamed_whole_and_not_retained(tmp_path):
    lines: list[str] = []
    done = process.run_agent(python("print('a' * 70000); print('b'); print('c', end='')"), tmp_path, on_line=lines.append)
    assert lines == ["a" * 70000, "b", "c"] and done.stdout == ""


def test_timeout_stops_the_agent_and_its_children_even_if_they_ignore_sigterm(tmp_path, monkeypatch):
    monkeypatch.setattr(process, "STOP_GRACE_SECONDS", 0.3)
    code = ("signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            "open('pid', 'w').write(str(child.pid))\ntime.sleep(60)")
    with process.agent_timeout(1.5), pytest.raises(subprocess.TimeoutExpired):
        process.run_agent(python(code), tmp_path)
    child = int((tmp_path / "pid").read_text())
    wait_for(lambda: not alive(child))


def test_a_leftover_child_holding_stdout_does_not_hang_a_finished_agent(tmp_path, monkeypatch):
    monkeypatch.setattr(process, "DRAIN_SECONDS", 0.3)
    started = time.monotonic()
    done = process.run_agent(python("subprocess.Popen(['sleep', '60']); print('ok')"), tmp_path)
    assert (done.returncode, done.stdout) == (0, "ok\n") and time.monotonic() - started < 10


def test_timeout_applies_after_the_agent_closes_its_output(tmp_path):
    with process.agent_timeout(1), pytest.raises(subprocess.TimeoutExpired):
        process.run_agent(python("os.close(1); time.sleep(60)"), tmp_path)


def test_signal_handlers_are_restored(tmp_path):
    before = [signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)]
    process.run_agent(python("pass"), tmp_path)
    assert process.run_command(python("sys.exit(4)"), tmp_path) == 4
    assert [signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)] == before


# --- workflow timeout and interruption -----------------------------------------------------------------------


def test_a_hanging_agent_times_out_and_the_next_spec_still_runs(rig):
    write_spec(rig.root, "EPIC-001", kind="epic")
    write_spec(rig.root, "SPEC-001", epic="EPIC-001")
    write_spec(rig.root, "SPEC-002", epic="EPIC-001")
    rig.agent("if 'SPEC-001' in sys.argv[-1]: time.sleep(60)", WRITE, DONE)
    rig.configure("agent_timeout_seconds = 7200", "agent_timeout_seconds = 2")
    assert rig.run("EPIC-001").returncode == 1
    report = rig.report()
    assert report["agent_timeout_seconds"] == 2
    assert [(e["id"], e["exit_code"]) for e in report["failed"]] == [("SPEC-001", 124)]
    assert "agent_timeout_seconds=2" in report["failed"][0]["reason"] and "status: BLOCKED" in rig.spec("SPEC-001")
    assert [e["id"] for e in report["completed"]] == ["SPEC-002"]


def test_a_timed_out_agent_that_changed_files_stops_the_run(rig):
    write_spec(rig.root, "EPIC-001", kind="epic")
    write_spec(rig.root, "SPEC-001", epic="EPIC-001")
    write_spec(rig.root, "SPEC-002", epic="EPIC-001")
    rig.agent(WRITE, "time.sleep(60)")
    rig.configure("agent_timeout_seconds = 7200", "agent_timeout_seconds = 2")
    assert rig.run("EPIC-001").returncode == 1
    assert "tree_blocked" in rig.report() and "status: READY" in rig.spec("SPEC-002")


@pytest.mark.parametrize("signum, whole_group", [(signal.SIGINT, True), (signal.SIGTERM, False), (signal.SIGHUP, True)])
def test_an_interrupted_run_stops_the_agent_and_records_the_spec(rig, signum, whole_group):
    write_spec(rig.root, "SPEC-001")
    rig.agent("open('agent.pid.tmp', 'w').write(str(os.getpid()))", "os.rename('agent.pid.tmp', 'agent.pid')",
              "time.sleep(60)")
    proc = rig.start("SPEC-001")
    pid_file = rig.root / "agent.pid"
    wait_for(pid_file.exists)
    # A terminal signals every process in the foreground group; `kill` and a service manager may signal only one.
    (os.killpg if whole_group else os.kill)(proc.pid, signum)
    _, err = proc.communicate(timeout=30)
    assert proc.returncode == 130 and "Run interrupted" in err and "Traceback" not in err
    assert not alive(int(pid_file.read_text()))
    report = rig.report()
    assert report["interrupted"] is True and report["failed"][0]["id"] == "SPEC-001"
    assert signal.Signals(signum).name in report["failed"][0]["reason"]
    assert "status: BLOCKED" in rig.spec("SPEC-001")


@pytest.mark.parametrize("value", ["-1", "true", '"1h"'])
def test_invalid_timeout_is_refused(rig, value):
    write_spec(rig.root, "SPEC-001")
    rig.agent(DONE)
    rig.configure("agent_timeout_seconds = 7200", f"agent_timeout_seconds = {value}")
    done = rig.run("SPEC-001")
    assert done.returncode != 0 and "agent_timeout_seconds must be" in done.stderr
    assert "status: READY" in rig.spec("SPEC-001")


def test_an_adapter_that_predates_the_limit_is_reported(rig):
    write_spec(rig.root, "SPEC-001")
    rig.agent(WRITE, DONE)
    adapter = rig.root / "scripts" / "ae-sdlc" / "providers" / "claude.py"
    adapter.write_text(adapter.read_text().replace("STOPS_ON_TIMEOUT = True", "STOPS_ON_TIMEOUT = False"))
    done = rig.run("SPEC-001")
    assert done.returncode == 0 and "cannot enforce agent_timeout_seconds" in done.stderr
    assert rig.report()["agent_timeout_seconds"] is None


# --- commits ------------------------------------------------------------------------------------------------


@pytest.fixture
def committing(rig) -> Rig:
    rig.configure("per_spec = false", "per_spec = true")
    write_spec(rig.root, "EPIC-001", kind="epic", title="Reports")
    write_spec(rig.root, "SPEC-001", epic="EPIC-001", title="Add export")
    write_spec(rig.root, "SPEC-002", epic="EPIC-001", title="Add import")
    rig.commit_all()
    return rig


def test_commits_are_off_by_default(rig):
    write_spec(rig.root, "SPEC-001")
    rig.commit_all()
    rig.agent(WRITE, DONE)
    assert rig.run("SPEC-001").returncode == 0
    assert git(rig.root, "rev-list", "--count", "HEAD").strip() == "1" and git(rig.root, "status", "--porcelain")


def test_each_accepted_spec_becomes_one_commit(committing):
    committing.agent(WRITE, DONE)
    assert committing.run("EPIC-001").returncode == 0
    assert git(committing.root, "log", "--format=%s").splitlines() == [
        "EPIC-001: DONE", "SPEC-002: Add import", "SPEC-001: Add export", "init"]
    report = committing.report()
    first = report["completed"][0]["commit"]
    assert set(git(committing.root, "show", "--format=", "--name-only", first).split()) == {
        "SPEC-001.txt", "docs/product/epics/SPEC-001.md"}
    body = git(committing.root, "show", "-s", "--format=%b", first)
    assert "added it" in body and "AE-SDLC-Run: " in body
    assert git(committing.root, "status", "--porcelain") == ""


def test_a_failed_spec_that_changed_nothing_commits_only_its_status(committing):
    failed = json.dumps(json.dumps({**ENVELOPE, "structured_output": {**RESULT, "status": "BLOCKED", "blockers": ["pick db"]}}))
    committing.agent(f"if 'SPEC-001' in sys.argv[-1]: print({failed}); sys.exit()", WRITE, DONE)
    committing.run("EPIC-001")
    assert git(committing.root, "log", "--format=%s").splitlines()[:2] == ["SPEC-002: Add import", "SPEC-001: BLOCKED"]
    assert git(committing.root, "status", "--porcelain") == ""


def test_partial_changes_of_a_failed_spec_are_not_committed(committing):
    failed = json.dumps(json.dumps({**ENVELOPE, "structured_output": {**RESULT, "status": "FAILED", "blockers": ["boom"]}}))
    committing.agent(WRITE, f"print({failed})")
    assert committing.run("EPIC-001").returncode == 1
    assert git(committing.root, "log", "--format=%s").splitlines() == ["init"]
    assert "SPEC-001.txt" in git(committing.root, "status", "--porcelain")
    again = committing.run("EPIC-001")
    assert again.returncode != 0 and "needs a clean working tree" in again.stderr


def test_a_rejecting_hook_stops_the_run_and_keeps_the_changes(committing):
    hook = committing.root / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho 'lint failed' >&2\nexit 1\n")
    hook.chmod(0o755)
    committing.agent(WRITE, DONE)
    assert committing.run("EPIC-001").returncode == 1
    report = committing.report()
    assert report["commit_error"]["id"] == "SPEC-001" and "lint failed" in report["commit_error"]["message"]
    assert [e["id"] for e in report["completed"]] == ["SPEC-001"] and "status: READY" in committing.spec("SPEC-002")
    assert (committing.root / "SPEC-001.txt").exists()


@pytest.mark.parametrize("spoil, message", [
    (lambda root: (root / "mine.txt").write_text("x"), "mine.txt"),
    (lambda root: git(root, "checkout", "-q", "--detach"), "detached HEAD"),
])
def test_an_unsuitable_checkout_is_refused_before_anything_starts(committing, spoil, message):
    spoil(committing.root)
    committing.agent(WRITE, DONE)
    done = committing.run("EPIC-001")
    assert done.returncode != 0 and message in done.stderr and "Traceback" not in done.stderr
    assert "status: READY" in committing.spec("SPEC-001")


def test_committed_work_can_be_qualified_in_the_same_run(committing):
    (committing.root / ".ae-sdlc" / "verification.toml").write_text(
        "schema_version = 1\n" + "".join(
            f'[{stage}]\nenabled = true\n[[{stage}.checks]]\nid = "ok"\nargv = ["true"]\n'
            for stage in ("validation", "qualification")))
    git(committing.root, "commit", "-qam", "policy")
    committing.agent(WRITE, DONE)
    assert committing.run("EPIC-001").returncode == 0
    assert committing.report()["checkpoints"][-1]["state"] == "QUALIFIED"


# --- usage --------------------------------------------------------------------------------------------------


def test_report_carries_usage_per_spec_and_in_total(rig):
    write_spec(rig.root, "EPIC-001", kind="epic")
    write_spec(rig.root, "SPEC-001", epic="EPIC-001", extra="complexity: hard")
    write_spec(rig.root, "SPEC-002", epic="EPIC-001")
    rig.agent(WRITE, DONE)
    assert rig.run("EPIC-001").returncode == 0
    report = rig.report()
    entry = report["completed"][0]
    assert entry["complexity"] == "hard" and "complexity" not in report["completed"][1]
    assert entry["usage"]["provider"] == "claude" and entry["usage"]["provider_reported_cost_usd"] == 0.25
    assert (rig.root / ".ae-sdlc-runtime" / "telemetry" / f"{entry['usage']['telemetry']}.json").is_file()
    assert report["usage"]["agent_runs"] == 2 and report["usage"]["provider_reported_cost_usd"] == 0.5
    assert report["usage"]["input_tokens"] == 32 and report["usage"]["incomplete"] == []


def test_unreported_usage_is_null_and_marks_the_total_incomplete():
    known = run_usage({"duration_ms": 5, "provider_reported_cost_usd": 0.1}, "claude", None)
    total = total_usage([known, run_usage(None, "cursor", "m")])
    assert total["provider_reported_cost_usd"] == 0.1 and total["input_tokens"] is None
    assert {"provider_reported_cost_usd", "input_tokens", "duration_ms"} <= set(total["incomplete"])
    assert total_usage([])["provider_reported_cost_usd"] is None
