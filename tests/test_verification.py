"""Verification policy, checkpoints, and the deterministic validate/qualify commands."""
from __future__ import annotations

import json
import subprocess
import sys
import types
from pathlib import Path

import pytest
from conftest import agent_result, run_entry, write_spec

from ae_sdlc.work.checkpoints import execute_check, qualify_work, validate_work
from ae_sdlc.work.verification_policy import Check, load_policy

needs_git = pytest.mark.skipif(subprocess.run(["git", "--version"], capture_output=True).returncode != 0,
                                reason="git is not installed")


def write_policy(root: Path, text: str) -> None:
    path = root / ".ae-sdlc" / "verification.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def command_policy(*checks: str, validation: bool = True, qualification: bool = False,
                   validation_rounds: int = 2, batch: int = 4) -> str:
    """A policy whose checks are argv tables already rendered as TOML."""
    parts = ["schema_version = 1", "", "[validation]", f"enabled = {'true' if validation else 'false'}",
             f"max_specs_per_batch = {batch}", f"max_remediation_rounds = {validation_rounds}", ""]
    if qualification:
        parts += ["[qualification]", "enabled = true", "max_remediation_rounds = 1", ""]
    parts.extend(checks)
    return "\n".join(parts) + "\n"


def argv_table(stage: str, check_id: str, argv: list[str], timeout: int = 30) -> str:
    rendered = ", ".join(json.dumps(part) for part in argv)
    return f"[[{stage}.checks]]\nid = {json.dumps(check_id)}\nargv = [{rendered}]\ntimeout_seconds = {timeout}\n"


def init_repo(root: Path) -> None:
    """A git work tree whose checkpoint files are ignored, so evidence is not part of the source identity."""
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / ".gitignore").write_text(".ae-sdlc-runtime/\n", encoding="utf-8")
    subprocess.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "add", ".gitignore"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "init"],
                   cwd=root, check=True)


def commit_all(root: Path) -> None:
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "work"],
                   cwd=root, check=True)


def passing_argv() -> list[str]:
    return [sys.executable, "-c", "raise SystemExit(0)"]


def failing_argv() -> list[str]:
    return [sys.executable, "-c", "raise SystemExit(1)"]


# --- policy ------------------------------------------------------------------------------------------------


def test_missing_policy_is_not_a_pass(tmp_path):
    policy = load_policy(tmp_path)
    assert policy.present is False and policy.valid is True
    code, document = validate_work(tmp_path)
    assert code == 1 and document["status"] == "not_configured"


def test_disabled_stage_is_not_a_pass(tmp_path):
    write_policy(tmp_path, "schema_version = 1\n[validation]\nenabled = false\n")
    code, document = validate_work(tmp_path)
    assert code == 1 and document["status"] == "not_configured"


@pytest.mark.parametrize("text, fragment", [
    ("schema_version = 2\n", "schema_version must be 1"),
    ("schema_version = 1\n[validation]\nenabled = true\n", "must list at least one check"),
    ('schema_version = 1\n[validation]\nenabled = true\n[[validation.checks]]\nid = "x"\nargv = "pytest"\n',
     "argv must be a non-empty array of strings"),
])
def test_invalid_policy_is_a_configuration_error_and_runs_nothing(tmp_path, monkeypatch, text, fragment):
    write_policy(tmp_path, text)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("a check ran")

    monkeypatch.setattr("ae_sdlc.work.checkpoints.execute_check", forbidden)
    policy = load_policy(tmp_path)
    assert policy.valid is False and fragment in policy.error
    code, document = validate_work(tmp_path)
    assert code == 1 and document["status"] == "configuration_error" and fragment in document["error"]


def test_omitted_limits_use_the_starting_defaults(tmp_path):
    write_policy(tmp_path, "schema_version = 1\n")
    policy = load_policy(tmp_path)
    assert policy.valid is True
    assert policy.implementation.max_remediation_rounds == 3
    assert policy.implementation.max_live_remediation_rounds == 1
    assert policy.validation.max_specs_per_batch == 4
    assert policy.validation.max_remediation_rounds == 2
    assert policy.qualification.max_remediation_rounds == 1
    assert policy.validation.enabled is False and policy.qualification.enabled is False


def test_a_failing_check_is_not_a_pass(tmp_path):
    write_policy(tmp_path, command_policy(argv_table("validation", "tests", failing_argv())))
    code, document = validate_work(tmp_path)
    assert code == 1 and document["status"] == "failed"
    assert document["checks"][0]["exit_code"] == 1 and document["checks"][0]["argv"] == failing_argv()


def test_check_argv_is_not_a_shell_and_drops_tracker_credentials(tmp_path, monkeypatch):
    seen = {}

    def fake_run(argv, **kwargs):
        seen["argv"] = argv
        seen["shell"] = kwargs["shell"]
        seen["env"] = kwargs["env"]
        return subprocess.CompletedProcess(argv, 3, stdout="out", stderr="err")

    monkeypatch.setattr("ae_sdlc.work.checkpoints.subprocess.run", fake_run)
    monkeypatch.setenv("LINEAR_API_KEY", "secret")
    monkeypatch.setenv("AE_SDLC_LINEAR_API_KEY", "secret")
    monkeypatch.setenv("ATLASSIAN_API_TOKEN", "secret")
    monkeypatch.setenv("AE_SDLC_ATLASSIAN_EMAIL", "secret")
    monkeypatch.setenv("AE_SDLC_KEEP", "yes")
    result = execute_check(tmp_path, Check("unit", ("tool", "arg"), 5, True), tmp_path / "logs" / "unit.log", None)
    assert seen["shell"] is False and seen["argv"] == ["tool", "arg"]
    assert "LINEAR_API_KEY" not in seen["env"] and "AE_SDLC_LINEAR_API_KEY" not in seen["env"]
    assert "ATLASSIAN_API_TOKEN" not in seen["env"] and "AE_SDLC_ATLASSIAN_EMAIL" not in seen["env"]
    assert seen["env"]["AE_SDLC_KEEP"] == "yes"
    assert result["status"] == "failed" and result["exit_code"] == 3


def test_a_timeout_is_a_failed_check(tmp_path, monkeypatch):
    def timed_out(argv, **_kwargs):
        raise subprocess.TimeoutExpired(argv, 1, output="partial", stderr="slow")

    monkeypatch.setattr("ae_sdlc.work.checkpoints.subprocess.run", timed_out)
    result = execute_check(tmp_path, Check("slow", ("tool",), 1, True), tmp_path / "slow.log", "abc")
    assert result["status"] == "failed" and result["timed_out"] is True and result["exit_code"] is None
    assert "partial" in (tmp_path / "slow.log").read_text(encoding="utf-8")


# --- qualification -----------------------------------------------------------------------------------------


def test_qualification_refuses_a_failed_validation_without_running_its_checks(tmp_path):
    marker = _probe(tmp_path, "qualified")
    script = tmp_path / "qualify_check.py"
    script.write_text(f"from pathlib import Path\nPath({str(marker)!r}).write_text('yes')\n", encoding="utf-8")
    write_policy(tmp_path, command_policy(
        argv_table("validation", "tests", failing_argv()),
        argv_table("qualification", "release", [sys.executable, str(script)]),
        qualification=True,
    ))
    code, validation = validate_work(tmp_path)
    assert code == 1 and validation["status"] == "failed"
    code, qualification = qualify_work(tmp_path, validation["checkpoint"])
    assert code == 1 and qualification["status"] == "validation_failed"
    assert not marker.exists()


@needs_git
def test_qualification_accepts_the_same_identity_and_rejects_a_later_tree(tmp_path):
    init_repo(tmp_path)
    marker = _probe(tmp_path, "qualified")
    script = tmp_path / "qualify_check.py"
    script.write_text(f"from pathlib import Path\nPath({str(marker)!r}).write_text('yes')\n", encoding="utf-8")
    write_policy(tmp_path, command_policy(
        argv_table("validation", "tests", passing_argv()),
        argv_table("qualification", "release", [sys.executable, str(script)]),
        qualification=True,
    ))
    commit_all(tmp_path)
    code, validation = validate_work(tmp_path)
    assert code == 0 and validation["status"] == "passed" and validation["identity"]
    code, qualification = qualify_work(tmp_path, validation["checkpoint"])
    assert code == 0 and qualification["status"] == "passed" and marker.is_file()
    marker.unlink()
    (tmp_path / "changed.txt").write_text("later", encoding="utf-8")
    code, again = qualify_work(tmp_path, validation["checkpoint"])
    assert code == 1 and again["status"] == "stale"
    assert not marker.exists()


@needs_git
def test_qualification_stays_pending_until_the_tree_is_committed(tmp_path):
    init_repo(tmp_path)
    marker = _probe(tmp_path, "qualified")
    script = tmp_path / "qualify_check.py"
    script.write_text(f"from pathlib import Path\nPath({str(marker)!r}).write_text('yes')\n", encoding="utf-8")
    write_policy(tmp_path, command_policy(
        argv_table("validation", "tests", passing_argv()),
        argv_table("qualification", "release", [sys.executable, str(script)]),
        qualification=True,
    ))
    code, validation = validate_work(tmp_path)
    assert code == 0 and validation["status"] == "passed"
    code, qualification = qualify_work(tmp_path, validation["checkpoint"])
    assert code == 1 and qualification["status"] == "pending" and "reachable commit" in qualification["error"]
    assert not marker.exists()


def _probe(root: Path, name: str) -> Path:
    """A file a check may write. `.ae-sdlc-runtime` is outside the source snapshot."""
    return root / ".ae-sdlc-runtime" / name


def _stage_file(root: Path, checkpoint_id: str, stage: str) -> dict:
    path = root / ".ae-sdlc-runtime" / "checkpoints" / checkpoint_id / f"{stage}.json"
    return json.loads(path.read_text(encoding="utf-8"))


@needs_git
def test_a_check_that_changes_tracked_files_is_not_a_pass(tmp_path):
    from ae_sdlc.work.checkpoints import checkpoint_batch, source_identity, spec_gate_met, status_summary_lines

    init_repo(tmp_path)
    script = tmp_path / "mutate.py"
    script.write_text("from pathlib import Path\nPath('generated.txt').write_text('changed')\n", encoding="utf-8")
    write_policy(tmp_path, command_policy(argv_table("validation", "tests", [sys.executable, "mutate.py"])))
    commit_all(tmp_path)
    summary = checkpoint_batch(tmp_path, ["SPEC-001"])
    assert summary["validation"] == "stale" and summary["state"] == "STALE" and summary["failed"] is True
    stored = _stage_file(tmp_path, summary["id"], "validation")
    assert stored["status"] == "stale" and stored["worktree_digest"]
    assert stored["worktree_digest"] != source_identity(tmp_path)["worktree_digest"]
    assert spec_gate_met(tmp_path, "SPEC-001", "validation") is False
    lines = status_summary_lines(tmp_path, [("SPEC-001", "DONE")])
    assert "Qualification: Stale" in lines and "Release readiness: Not qualified" in lines


@needs_git
def test_a_later_commit_of_the_same_tree_does_not_rewrite_validation_origin(tmp_path):
    from ae_sdlc.work.checkpoints import (
        StageEvidence, SourceIdentity, evidence_is_current, source_identity,
    )
    from ae_sdlc.work.verification_policy import load_policy

    init_repo(tmp_path)
    write_policy(tmp_path, command_policy(
        argv_table("validation", "tests", passing_argv()),
        argv_table("qualification", "release", passing_argv()),
        qualification=True,
    ))
    commit_all(tmp_path)
    code, validation = validate_work(tmp_path)
    assert code == 0 and validation["status"] == "passed"
    original = _stage_file(tmp_path, validation["checkpoint"], "validation")
    subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "same tree"],
        cwd=tmp_path, check=True,
    )
    code, qualification = qualify_work(tmp_path, validation["checkpoint"])
    assert code == 0 and qualification["status"] == "passed"
    kept = _stage_file(tmp_path, validation["checkpoint"], "validation")
    assert kept["identity"] == original["identity"]
    assert kept["git_head"] == original["git_head"]
    assert kept["checks"][0]["identity"] == original["identity"]
    current = source_identity(tmp_path)
    assert current["git_head"] != original["git_head"]
    policy = load_policy(tmp_path)
    assert evidence_is_current(StageEvidence.from_document(kept), SourceIdentity.from_mapping(current), policy)
    qualified = _stage_file(tmp_path, validation["checkpoint"], "qualification")
    assert qualified["git_head"] == current["git_head"] and qualified["identity"] == current["identity"]
    rewritten = json.loads(json.dumps(kept))
    rewritten["identity"] = current["identity"]
    for check in rewritten["checks"]:
        check["identity"] = current["identity"]
    assert evidence_is_current(StageEvidence.from_document(rewritten), SourceIdentity.from_mapping(current), policy) is False


@needs_git
def test_commit_scoped_evidence_does_not_cover_a_new_commit(tmp_path):
    from ae_sdlc.work.checkpoints import StageEvidence, SourceIdentity, evidence_is_current, source_identity
    from ae_sdlc.work.verification_policy import load_policy

    init_repo(tmp_path)
    write_policy(tmp_path, command_policy(
        argv_table("validation", "tests", passing_argv()),
        argv_table("qualification", "release", passing_argv()),
        qualification=True,
    ))
    commit_all(tmp_path)
    _code, validation = validate_work(tmp_path)
    path = tmp_path / ".ae-sdlc-runtime" / "checkpoints" / validation["checkpoint"] / "validation.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["identity_scope"] = "commit"
    for check in document["checks"]:
        check["identity_scope"] = "commit"
    path.write_text(json.dumps(document), encoding="utf-8")
    policy = load_policy(tmp_path)
    current = source_identity(tmp_path)
    assert evidence_is_current(StageEvidence.from_document(document), SourceIdentity.from_mapping(current), policy)
    subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "same tree"],
        cwd=tmp_path, check=True,
    )
    later = source_identity(tmp_path)
    assert evidence_is_current(StageEvidence.from_document(document), SourceIdentity.from_mapping(later), policy) is False
    code, qualification = qualify_work(tmp_path, validation["checkpoint"])
    assert code == 1 and qualification["status"] == "stale"
    kept = json.loads(path.read_text(encoding="utf-8"))
    assert kept["git_head"] == document["git_head"] and kept["identity"] == document["identity"]


@needs_git
def test_a_policy_change_makes_passed_evidence_stale_for_every_reader(tmp_path, monkeypatch):
    from dataclasses import replace

    from ae_sdlc.work.checkpoints import checkpoint_batch, requirements_met, spec_gate_met, status_summary_lines
    from ae_sdlc.work.verification_policy import load_policy

    init_repo(tmp_path)
    write_policy(tmp_path, command_policy(
        argv_table("validation", "tests", passing_argv()),
        argv_table("qualification", "release", passing_argv()),
        qualification=True,
    ))
    commit_all(tmp_path)
    summary = checkpoint_batch(tmp_path, ["SPEC-001"])
    assert summary["qualification"] == "passed" and summary["state"] == "QUALIFIED"
    assert spec_gate_met(tmp_path, "SPEC-001", "qualification") is True
    assert requirements_met(tmp_path, ["SPEC-001"], ["qualification"]) is True
    assert "Release readiness: Qualified" in status_summary_lines(tmp_path, [("SPEC-001", "DONE")])

    monkeypatch.setattr(
        "ae_sdlc.work.checkpoints.load_policy",
        lambda root: replace(load_policy(root), digest="different"),
    )
    assert spec_gate_met(tmp_path, "SPEC-001", "qualification") is False
    assert spec_gate_met(tmp_path, "SPEC-001", "validation") is False
    assert requirements_met(tmp_path, ["SPEC-001"], ["qualification"]) is False
    lines = status_summary_lines(tmp_path, [("SPEC-001", "DONE")])
    assert "Qualification: Stale" in lines and "Release readiness: Not qualified" in lines
    code, again = qualify_work(tmp_path, summary["id"])
    assert code == 1 and again["status"] == "stale"


@needs_git
def test_qualification_remediation_does_not_retarget_validation_onto_a_new_tree(tmp_path):
    init_repo(tmp_path)
    write_policy(tmp_path, command_policy(
        argv_table("validation", "tests", passing_argv()),
        argv_table("qualification", "release", failing_argv()),
        qualification=True,
    ))
    commit_all(tmp_path)
    _code, validation = validate_work(tmp_path)
    code, qualification = qualify_work(tmp_path, validation["checkpoint"])
    assert code == 1 and qualification["status"] == "failed"
    original = _stage_file(tmp_path, validation["checkpoint"], "validation")

    def run_agent(_prompt):
        (tmp_path / "fix.txt").write_text("fix", encoding="utf-8")

    code, remediated = qualify_work(tmp_path, validation["checkpoint"], remediate=True, run_agent=run_agent)
    assert code == 1 and remediated["status"] == "stale"
    kept = _stage_file(tmp_path, validation["checkpoint"], "validation")
    assert kept["identity"] == original["identity"] and kept["git_head"] == original["git_head"]
    assert kept["checks"][0]["identity"] == original["checks"][0]["identity"]


# --- remediation -------------------------------------------------------------------------------------------


@needs_git
def test_remediate_stops_at_the_ceiling_and_ignores_commands_stored_in_the_result(tmp_path, monkeypatch):
    init_repo(tmp_path)
    write_policy(tmp_path, command_policy(argv_table("validation", "tests", failing_argv()), validation_rounds=1))
    code, validation = validate_work(tmp_path)
    assert validation["status"] == "failed"
    stored = tmp_path / ".ae-sdlc-runtime" / "checkpoints" / validation["checkpoint"] / "validation.json"
    document = json.loads(stored.read_text(encoding="utf-8"))
    document["checks"][0]["argv"] = ["echo", "pwned"]
    stored.write_text(json.dumps(document), encoding="utf-8")
    seen: list[tuple[str, ...]] = []
    prompts: list[str] = []

    def spy(root, check, log_path, identity):
        seen.append(check.argv)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text("", encoding="utf-8")
        return {"id": check.id, "argv": list(check.argv), "exit_code": 1, "duration_seconds": 0,
                "timed_out": False, "status": "failed", "required": True, "identity": identity,
                "log": f"logs/{check.id}.log"}

    monkeypatch.setattr("ae_sdlc.work.checkpoints.execute_check", spy)

    def run_agent(prompt):
        prompts.append(prompt)
        return 0, None

    code, first = validate_work(tmp_path, validation["checkpoint"], remediate=True, run_agent=run_agent)
    assert code == 1 and first["status"] == "failed"
    assert seen == [tuple(failing_argv())]
    assert prompts and "pwned" not in prompts[0]
    code, second = validate_work(tmp_path, validation["checkpoint"], remediate=True, run_agent=run_agent)
    assert code == 1 and second["status"] == "refused" and "exhausted" in second["error"]
    assert len(prompts) == 1


def test_requeue_and_a_later_workflow_keep_the_implementation_count(project):
    write_spec(project, "SPEC-001")
    assert work(project, "start", "SPEC-001")[1]["remediation"]["implementation_remaining"] == 3
    path = project / ".ae-sdlc-runtime" / "result.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"status": "FAILED", "summary": "no", "blockers": ["still"],
                                "remediation_rounds_used": 10}), encoding="utf-8")
    assert work(project, "finish", "SPEC-001", "--result-file", str(path))[0] == 0
    assert work(project, "recover", "SPEC-001", "--requeue")[0] == 0
    again = work(project, "start", "SPEC-001")[1]
    assert again["remediation"]["implementation_used"] == 3
    assert again["remediation"]["implementation_remaining"] == 0
    count = json.loads((project / ".ae-sdlc-runtime" / "remediation" / "SPEC-001.json").read_text(encoding="utf-8"))
    assert count["implementation"] == 3


# --- workflow ----------------------------------------------------------------------------------------------


@pytest.fixture
def runner(project, load_store, monkeypatch):
    import providers
    import run_workflow
    monkeypatch.setattr(run_workflow, "ROOT", project)
    monkeypatch.setattr(run_workflow, "RUNTIME", project / ".ae-sdlc-runtime" / "runs")
    monkeypatch.setattr(run_workflow, "SCHEMA", project / ".ae-sdlc" / "schemas" / "execute-result.schema.json")
    calls: list[str] = []
    tails: list[str] = []

    def fake_run(skill, args, tail, schema, model, background=False):
        calls.append(args)
        tails.append(tail)
        assert skill == "execute-work" and background is True
        relative = f"implemented/{args}.txt"
        path = project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(args, encoding="utf-8")
        return 0, agent_result("COMPLETED", summary="ok", changed_files=[relative])

    monkeypatch.setattr(providers, "resolve", lambda n=None: "fake")
    monkeypatch.setattr(providers, "load", lambda n: types.SimpleNamespace(run=fake_run, check_cli=lambda: None))
    return types.SimpleNamespace(main=run_workflow.main, calls=calls, tails=tails, project=project)


def test_a_disabled_policy_keeps_the_spec_run_successful(runner, project):
    write_spec(project, "SPEC-001")
    assert runner.main(["nightly", "SPEC-001"]) == 0
    report = json.loads(next((project / ".ae-sdlc-runtime" / "runs").glob("*-nightly/report.json")).read_text())
    assert report["verification_failed"] is False
    checkpoint = report["checkpoints"][0]
    assert checkpoint["validation"] == "not_configured"
    assert checkpoint["qualification"] == "not_configured"
    assert checkpoint["state"] == "QUALIFICATION_PENDING"
    assert runner.calls == ["SPEC-001"]


def test_unconfigured_qualification_does_not_block_the_next_spec(runner, project):
    _set_workflow(project, **{"max_specs = 10": "max_specs = 1"})
    write_spec(project, "EPIC-001", kind="epic")
    write_spec(project, "SPEC-001", epic="EPIC-001")
    write_spec(project, "SPEC-002", epic="EPIC-001")
    assert runner.main(["nightly", "EPIC-001"]) == 0
    assert runner.calls == ["SPEC-001"]
    runner.calls.clear()
    assert runner.main(["nightly", "EPIC-001"]) == 0
    assert runner.calls == ["SPEC-002"]


def test_required_qualification_fails_the_run_when_it_is_not_configured(runner, project):
    _set_workflow(project, **{"required = false": "required = true"})
    write_spec(project, "SPEC-001")
    assert runner.main(["nightly", "SPEC-001"]) == 1
    report = json.loads(next((project / ".ae-sdlc-runtime" / "runs").glob("*-nightly/report.json")).read_text())
    checkpoint = report["checkpoints"][0]
    assert report["verification_failed"] is True
    assert checkpoint["qualification"] == "not_configured"
    assert checkpoint["state"] == "QUALIFICATION_FAILED"


def test_failed_validation_does_not_run_the_spec_again(runner, project):
    write_policy(project, command_policy(argv_table("validation", "tests", failing_argv())))
    write_spec(project, "SPEC-001")
    assert runner.main(["nightly", "SPEC-001"]) == 1
    assert runner.calls == ["SPEC-001"]
    report = json.loads(next((project / ".ae-sdlc-runtime" / "runs").glob("*-nightly/report.json")).read_text())
    assert report["checkpoints"][0]["validation"] == "failed"
    assert report["completed"][0]["id"] == "SPEC-001"


def test_an_untrusted_policy_fails_the_run_without_starting_an_agent(runner, project):
    write_policy(project, "schema_version = 9\n")
    write_spec(project, "SPEC-001", status="DRAFT")
    assert runner.main(["nightly", "SPEC-001"]) == 1
    assert runner.calls == []


def test_a_workflow_does_not_reset_the_remediation_count(runner, project):
    write_spec(project, "SPEC-001")
    path = project / ".ae-sdlc-runtime" / "result.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    work(project, "start", "SPEC-001")
    path.write_text(json.dumps({"status": "FAILED", "summary": "no", "blockers": ["still"],
                                "remediation_rounds_used": 10}), encoding="utf-8")
    work(project, "finish", "SPEC-001", "--result-file", str(path))
    work(project, "recover", "SPEC-001", "--requeue")
    assert runner.main(["nightly", "SPEC-001"]) == 0
    assert runner.calls == ["SPEC-001"]
    assert "implementation_remediation_remaining=0" in runner.tails[0]
    count = json.loads((project / ".ae-sdlc-runtime" / "remediation" / "SPEC-001.json").read_text(encoding="utf-8"))
    assert count["implementation"] == 3


def test_owed_stages_are_reported_when_the_policy_does_not_run_them(runner, project, monkeypatch):
    import providers
    write_spec(project, "SPEC-001")

    def fake_run(skill, args, tail, schema, model, background=False):
        return 0, agent_result("COMPLETED", summary="ok", pending_stages=["batch_validation"])

    monkeypatch.setattr(providers, "load", lambda n: types.SimpleNamespace(run=fake_run, check_cli=lambda: None))
    assert runner.main(["nightly", "SPEC-001"]) == 0
    report = json.loads(next((project / ".ae-sdlc-runtime" / "runs").glob("*-nightly/report.json")).read_text())
    assert report["verification_owed"] == [{"id": "SPEC-001", "stage": "batch_validation"}]
    assert report["verification_failed"] is False


def test_validate_work_does_not_replace_the_harness_check(project):
    disabled = run_entry(project, "validate-work")
    assert disabled.returncode == 1 and "not_configured" in disabled.stdout
    harness = run_entry(project, "validate")
    assert harness.returncode == 0 and "OK" in harness.stdout
    missing = run_entry(project, "qualify-work")
    assert missing.returncode != 0


def work(project: Path, *args: str) -> tuple[int, dict]:
    proc = subprocess.run([sys.executable, "-I", str(project / "ae-sdlc"), "work", *args], cwd=project,
                          capture_output=True, text=True, encoding="utf-8")
    return proc.returncode, json.loads(proc.stdout) if proc.stdout.strip() else {}


def _workflow(project: Path, text: str) -> None:
    path = project / ".ae-sdlc" / "workflows" / "nightly.toml"
    path.write_text(text, encoding="utf-8")


def _set_workflow(project: Path, **replacements: str) -> None:
    path = project / ".ae-sdlc" / "workflows" / "nightly.toml"
    text = path.read_text(encoding="utf-8")
    for old, new in replacements.items():
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")


def test_failed_validation_stops_the_next_batch(runner, project):
    _set_workflow(project, **{"size = 4": "size = 1"})
    write_policy(project, command_policy(argv_table("validation", "tests", failing_argv()), batch=1))
    write_spec(project, "EPIC-001", kind="epic")
    write_spec(project, "SPEC-001", epic="EPIC-001")
    write_spec(project, "SPEC-002", epic="EPIC-001")
    assert runner.main(["nightly", "EPIC-001"]) == 1
    assert runner.calls == ["SPEC-001"]


@needs_git
def test_workflow_end_qualifies_once_and_manual_does_not(runner, project):
    init_repo(project)
    marker = _probe(project, "qualified-count.txt")
    script = project / "qualify_check.py"
    script.write_text(
        "from pathlib import Path\n"
        f"p = Path({str(marker)!r})\n"
        "p.write_text(str(int(p.read_text()) + 1) if p.exists() else '1')\n",
        encoding="utf-8")
    write_policy(project, command_policy(
        argv_table("validation", "tests", passing_argv()),
        argv_table("qualification", "release", [sys.executable, str(script)]),
        qualification=True, batch=1,
    ))
    _set_workflow(project, **{"size = 4": "size = 1"})
    write_spec(project, "EPIC-001", kind="epic", extra='exit_requirements: ["qualification"]')
    write_spec(project, "SPEC-001", epic="EPIC-001")
    write_spec(project, "SPEC-002", epic="EPIC-001")
    commit_all(project)
    assert runner.main(["nightly", "EPIC-001"]) == 0
    assert runner.calls == ["SPEC-001", "SPEC-002"]
    assert not marker.exists()
    commit_all(project)
    runner.calls.clear()
    assert runner.main(["nightly", "EPIC-001"]) == 0
    assert runner.calls == []
    assert marker.read_text(encoding="utf-8") == "1"

    marker.unlink()
    _set_workflow(project, **{'trigger = "workflow_end"': 'trigger = "manual"'})
    write_spec(project, "SPEC-003", epic="EPIC-001")
    runner.calls.clear()
    assert runner.main(["nightly", "EPIC-001"]) == 0
    assert runner.calls == ["SPEC-003"]
    assert not marker.exists()


@needs_git
def test_continue_on_failure_does_not_cross_a_dirty_tree(runner, project, monkeypatch):
    import providers
    init_repo(project)
    write_spec(project, "EPIC-001", kind="epic")
    write_spec(project, "SPEC-001", epic="EPIC-001")
    write_spec(project, "SPEC-002", epic="EPIC-001")

    def fake_run(skill, args, tail, schema, model, background=False):
        runner.calls.append(args)
        if args == "SPEC-001":
            (project / "dirty.txt").write_text("changed", encoding="utf-8")
            return 0, agent_result("FAILED", blockers=["boom"])
        return 0, agent_result("COMPLETED", summary="ok")

    monkeypatch.setattr(providers, "load", lambda n: types.SimpleNamespace(run=fake_run, check_cli=lambda: None))
    runner.calls.clear()
    assert runner.main(["nightly", "EPIC-001"]) == 1
    assert runner.calls == ["SPEC-001"]
    report = json.loads(next((project / ".ae-sdlc-runtime" / "runs").glob("*-nightly/report.json")).read_text())
    assert "working tree" in report["tree_blocked"]


@needs_git
def test_a_later_run_resumes_qualification_without_repeating_the_spec(runner, project):
    init_repo(project)
    commit_all(project)
    marker = _probe(project, "qualified")
    script = project / "qualify_check.py"
    script.write_text(f"from pathlib import Path\nPath({str(marker)!r}).write_text('yes')\n", encoding="utf-8")
    write_policy(project, command_policy(
        argv_table("validation", "tests", passing_argv()),
        argv_table("qualification", "release", [sys.executable, str(script)]),
        qualification=True,
    ))
    write_spec(project, "SPEC-001")
    (project / "uncommitted.txt").write_text("not a commit yet", encoding="utf-8")
    assert runner.main(["nightly", "SPEC-001"]) == 0
    assert not marker.exists()
    commit_all(project)
    runner.calls.clear()
    assert runner.main(["nightly", "SPEC-001"]) == 0
    assert runner.calls == []
    assert marker.is_file()


def _qualification_gate(project):
    from ae_sdlc.work.backends.local import LocalWorkBackend
    from ae_sdlc.work.service import WorkService
    from work_store import WorkStore

    write_spec(project, "EPIC-001", kind="epic", extra='exit_requirements: ["qualification"]')
    write_spec(project, "SPEC-001", epic="EPIC-001", status="DONE")
    write_spec(project, "SPEC-002", epic="EPIC-001", deps=["SPEC-001"], extra="dependency_gate: qualification")
    return WorkService(LocalWorkBackend(WorkStore(project)), root=project)


def test_unconfigured_qualification_does_not_open_the_gate(project):
    from ae_sdlc.work.checkpoints import checkpoint_batch

    service = _qualification_gate(project)
    assert [item.id for item in service.eligible_specs("EPIC-001")] == []
    assert service.epic_progress("EPIC-001")["complete"] is False
    summary = checkpoint_batch(project, ["SPEC-001"], release_spec_ids=["SPEC-001", "SPEC-002"])
    assert summary["validation"] == "not_configured"
    assert summary["qualification"] == "not_configured"
    assert summary["state"] == "QUALIFICATION_PENDING"
    assert summary["failed"] is False
    assert [item.id for item in service.eligible_specs("EPIC-001")] == []
    service.backend.transition("SPEC-002", "DONE")
    progress = service.epic_progress("EPIC-001")
    assert progress["complete"] is False
    assert progress["evidence_ready"] is False
    lines = service.workflow_status_lines("EPIC-001")
    assert "Qualification: Not configured" in lines
    assert "Release readiness: Not qualified" in lines


def test_passed_validation_without_qualification_stays_unqualified(project):
    from ae_sdlc.work.checkpoints import checkpoint_batch

    service = _qualification_gate(project)
    write_policy(project, command_policy(argv_table("validation", "tests", passing_argv())))
    summary = checkpoint_batch(project, ["SPEC-001"], release_spec_ids=["SPEC-001", "SPEC-002"])
    assert summary["validation"] == "passed"
    assert summary["qualification"] == "not_configured"
    assert summary["state"] == "QUALIFICATION_PENDING"
    assert summary["failed"] is False
    assert [item.id for item in service.eligible_specs("EPIC-001")] == []


@needs_git
def test_passed_qualification_opens_the_gate_and_can_finish_the_epic(project):
    from ae_sdlc.work.checkpoints import checkpoint_batch

    init_repo(project)
    service = _qualification_gate(project)
    write_policy(project, command_policy(
        argv_table("validation", "tests", passing_argv()),
        argv_table("qualification", "release", passing_argv()),
        qualification=True,
    ))
    commit_all(project)
    summary = checkpoint_batch(project, ["SPEC-001"], release_spec_ids=["SPEC-001", "SPEC-002"])
    assert summary["validation"] == "passed"
    assert summary["qualification"] == "passed"
    assert summary["state"] == "QUALIFIED"
    assert [item.id for item in service.eligible_specs("EPIC-001")] == ["SPEC-002"]
    service.backend.transition("SPEC-002", "DONE")
    assert service.epic_progress("EPIC-001")["complete"] is False
    commit_all(project)
    finished = checkpoint_batch(project, ["SPEC-001", "SPEC-002"], release_spec_ids=["SPEC-001", "SPEC-002"])
    assert finished["qualification"] == "passed"
    assert finished["state"] == "QUALIFIED"
    assert service.epic_progress("EPIC-001")["complete"] is True
    lines = service.workflow_status_lines("EPIC-001")
    assert "Qualification: Passed" in lines
    assert "Release readiness: Qualified" in lines


def test_not_required_does_not_apply_the_qualification_gate(project):
    from ae_sdlc.work.checkpoints import _assign_state, checkpoint_batch, spec_gate_met

    service = _qualification_gate(project)
    summary = checkpoint_batch(project, ["SPEC-001"], release_spec_ids=["SPEC-001", "SPEC-002"])
    assert spec_gate_met(project, "SPEC-001", "qualification") is False
    directory = project / ".ae-sdlc-runtime" / "checkpoints" / summary["id"]
    qualification = json.loads((directory / "qualification.json").read_text(encoding="utf-8"))
    qualification["status"] = "not_required"
    (directory / "qualification.json").write_text(json.dumps(qualification), encoding="utf-8")
    checkpoint = json.loads((directory / "checkpoint.json").read_text(encoding="utf-8"))
    assert _assign_state(
        project, checkpoint, qualification_due=False, qualification_required=False, qualification_deferred=False,
    ) == "QUALIFICATION_PENDING"
    assert spec_gate_met(project, "SPEC-001", "qualification") is True
    assert [item.id for item in service.eligible_specs("EPIC-001")] == ["SPEC-002"]
