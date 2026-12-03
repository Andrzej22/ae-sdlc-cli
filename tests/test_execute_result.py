"""The execute-work result contract: strict parsing, the schema it mirrors, and verification against git."""
from __future__ import annotations

import json
import shutil
import subprocess
import types
from pathlib import Path

import pytest
from conftest import agent_result, write_spec

from ae_sdlc import installer
from ae_sdlc.work import worktree
from ae_sdlc.work.markers import embed_evidence, metadata_evidence
from ae_sdlc.work.result import (
    OPTIONAL, REQUIRED, V2_OPTIONAL, V2_REQUIRED, ExpectedEvidence, InvalidResult, apply_implementation_checks,
    expected_evidence, parse_execute_result, verify_changes,
)

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout


def init_repo(root: Path) -> None:
    git(root, "init", "-q")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "init")


# --- parsing ---------------------------------------------------------------------------------------------

def test_parser_mirrors_the_installed_schema():
    schema = json.loads((installer.DATA / "core" / ".ae-sdlc" / "schemas" / "execute-result.schema.json").read_text())
    v1, v2 = schema["$defs"]["v1"], schema["$defs"]["v2"]
    assert set(v1["required"]) == set(REQUIRED)
    assert set(v1["properties"]) == set(REQUIRED) | set(OPTIONAL)
    assert v1["additionalProperties"] is False and v2["additionalProperties"] is False
    assert set(v2["required"]) == set(V2_REQUIRED)
    assert set(v2["properties"]) == set(V2_REQUIRED) | set(V2_OPTIONAL)
    for status in v1["properties"]["status"]["enum"]:
        parse_execute_result(agent_result(status))
    with pytest.raises(InvalidResult):
        parse_execute_result(agent_result("DONE"))


def test_a_complete_result_is_returned_unchanged():
    result = agent_result("COMPLETED", summary="ok", changed_files=["a.py"], command_run="pytest",
                          comments=[{"work_item_id": "S-1", "text": "note"}])
    assert parse_execute_result(result) == result


@pytest.mark.parametrize("raw, problem", [
    ([], "not a JSON object"),
    ({"status": "COMPLETED", "summary": "ok", "blockers": []}, "missing field: changed_files"),
    ({**agent_result(), "extra": 1}, "unexpected field: extra"),
    ({**agent_result(), "changed_files": "a.py"}, "changed_files must be a list of strings"),
    ({**agent_result(), "blockers": [1]}, "blockers must be a list of strings"),
    ({**agent_result(), "command_run": 0}, "command_run must be a string or null"),
    ({**agent_result(), "summary": None}, "summary must be a string"),
    ({**agent_result(), "comments": [{"text": "x"}]}, "comments must be a list"),
])
def test_invalid_results_name_the_problem(raw, problem):
    with pytest.raises(InvalidResult, match=problem):
        parse_execute_result(raw)


def check(**fields) -> dict:
    return {"stage": "implementation", "status": "passed", "summary": "scoped check", "command": "unit", **fields}


def test_remediation_rounds_used_is_optional():
    assert parse_execute_result(agent_result(remediation_rounds_used=2))["remediation_rounds_used"] == 2
    assert parse_execute_result(agent_result(remediation_rounds_used=None))["remediation_rounds_used"] is None


@pytest.mark.parametrize("value", [-1, True, 1.5, "1"])
def test_remediation_rounds_used_must_be_a_non_negative_integer(value):
    with pytest.raises(InvalidResult, match="remediation_rounds_used"):
        parse_execute_result(agent_result(remediation_rounds_used=value))


def test_passed_checks_and_pending_stages_round_trip():
    result = agent_result("COMPLETED", checks=[check()], pending_stages=["batch_validation", "release_qualification"])
    assert parse_execute_result(result) == result
    assert apply_implementation_checks(result) is result


def test_a_failure_class_with_its_required_evidence_is_accepted():
    evidenced = check(status="failed", failure_class="MODEL_VARIANCE", evidence="same prompt, two scores")
    preexisting = check(status="inconclusive", failure_class="PRE_EXISTING_FAILURE", evidence="failed on the baseline")
    result = agent_result("FAILED", checks=[evidenced, preexisting])
    assert parse_execute_result(result)["checks"] == [evidenced, preexisting]


@pytest.mark.parametrize("raw, problem", [
    ({**agent_result(), "checks": {}}, "checks must be a list"),
    ({**agent_result(), "checks": [{"stage": "batch"}]}, "must be an implementation check object"),
    ({**agent_result(), "checks": [check(stage="release")]}, "stage must be implementation"),
    ({**agent_result(), "checks": [check(status="failed")]}, "failure_class is required"),
    ({**agent_result(), "checks": [check(failure_class="UNKNOWN")]}, "must be null when the check passed"),
    ({**agent_result(), "checks": [check(status="failed", failure_class="PRE_EXISTING_FAILURE")]},
     "evidence is required for PRE_EXISTING_FAILURE"),
    ({**agent_result(), "checks": [check(status="inconclusive", failure_class="MODEL_VARIANCE", evidence="  ")]},
     "evidence is required for MODEL_VARIANCE"),
    ({**agent_result(), "checks": [check(id="bad id")]}, "id must be a token"),
    ({**agent_result(), "checks": [check(status="failed", failure_class="NOPE")]}, "not a known class"),
    ({**agent_result(), "pending_stages": ["implementation"]}, "pending_stages must be a list"),
])
def test_invalid_evidence_names_the_problem(raw, problem):
    with pytest.raises(InvalidResult, match=problem):
        parse_execute_result(raw)


def test_schema_v2_records_agent_evidence_without_trusting_its_exit_code():
    result = {
        "schema_version": 2, "status": "COMPLETED", "work_items": ["DOM-344"],
        "changed_files": ["src/a.py"], "blockers": [], "summary": "done", "comments": [],
        "failures": [],
        "verification": {
            "implementation": "PASSED",
            "checks": [{"id": "outcome-invariants", "command": "pytest tests/test_outcomes.py",
                        "status": "passed", "exit_code": 0}],
        },
    }
    parsed = parse_execute_result(result)
    assert parsed["evidence_source"] == "agent"
    assert parsed["verification"]["implementation"] == "PASSED"
    assert parsed["verification"]["checks"][0]["status"] == "PASSED"
    assert parsed["verification"]["checks"][0]["evidence_source"] == "agent"
    claimed = {**result, "verification": {"implementation": "PASSED", "checks": [
        {"id": "outcome-invariants", "status": "PASSED", "exit_code": 1}]}}
    assert apply_implementation_checks(parse_execute_result(claimed))["status"] == "COMPLETED"
    failed = {**result, "verification": {"implementation": "FAILED", "checks": [
        {"id": "outcome-invariants", "status": "FAILED", "failure_class": "IN_SCOPE_REGRESSION", "summary": "broke"}]}}
    downgraded = apply_implementation_checks(parse_execute_result(failed))
    assert downgraded["status"] == "FAILED"
    assert any("broke" in item for item in downgraded["blockers"])


def v2_result(implementation: str, checks: list[dict] | None = None, status: str = "COMPLETED") -> dict:
    return {
        "schema_version": 2, "status": status, "work_items": ["SPEC-001"], "changed_files": ["src/a.py"],
        "blockers": [], "summary": "done", "comments": [], "failures": [],
        "verification": {"implementation": implementation, "checks": checks or []},
    }


def test_completed_requires_passing_evidence_for_every_required_check():
    required = ExpectedEvidence(("authorization-invariant", "repository-contract"))
    passed = v2_result("PASSED", [
        {"id": "authorization-invariant", "status": "PASSED"},
        {"id": "repository-contract", "status": "PASSED", "exit_code": 1},
    ])
    assert apply_implementation_checks(parse_execute_result(passed), required)["status"] == "COMPLETED"
    pending = apply_implementation_checks(parse_execute_result(v2_result("PENDING")))
    stale = apply_implementation_checks(parse_execute_result(v2_result("STALE")), required)
    missing = apply_implementation_checks(parse_execute_result(v2_result("PASSED", [
        {"id": "authorization-invariant", "status": "PASSED"}])), required)
    assert pending["status"] == "FAILED" and "implementation check pending: implementation evidence" in pending["blockers"]
    assert stale["status"] == "FAILED" and any("stale" in item for item in stale["blockers"])
    assert missing["status"] == "FAILED" and "required check missing: repository-contract" in missing["blockers"]
    empty = apply_implementation_checks(parse_execute_result(v2_result("PASSED")))
    assert empty["status"] == "FAILED" and "implementation evidence is missing" in empty["blockers"]


def test_not_required_is_accepted_only_when_the_spec_allows_it():
    allowed = ExpectedEvidence(not_required=True)
    opted_out = apply_implementation_checks(parse_execute_result(v2_result("NOT_REQUIRED")), allowed)
    assert opted_out["status"] == "COMPLETED"
    refused = apply_implementation_checks(parse_execute_result(v2_result("NOT_REQUIRED")))
    assert refused["status"] == "FAILED" and "does not allow it" in refused["blockers"][-1]
    still_pending = apply_implementation_checks(parse_execute_result(v2_result("PENDING")), allowed)
    assert still_pending["status"] == "FAILED"
    conflict = ExpectedEvidence(("authorization-invariant",), not_required=True)
    both = apply_implementation_checks(parse_execute_result(v2_result("PASSED", [
        {"id": "authorization-invariant", "status": "PASSED"}])), conflict)
    assert both["status"] == "FAILED" and "not_required" in both["blockers"][-1]


def test_a_spec_that_declares_nothing_treats_checks_as_not_required():
    undeclared_passed = apply_implementation_checks(
        parse_execute_result(v2_result("PASSED", [{"id": "authorization-invariant", "status": "PASSED"}])),
        ExpectedEvidence())
    assert undeclared_passed["status"] == "COMPLETED"
    undeclared_empty = apply_implementation_checks(agent_result("COMPLETED"), ExpectedEvidence())
    assert undeclared_empty["status"] == "COMPLETED"
    undeclared_not_required = apply_implementation_checks(
        parse_execute_result(v2_result("NOT_REQUIRED")), ExpectedEvidence())
    assert undeclared_not_required["status"] == "COMPLETED"
    undeclared_failed = apply_implementation_checks(
        agent_result("COMPLETED", checks=[check(status="failed", failure_class="IN_SCOPE_REGRESSION", summary="broke")]),
        ExpectedEvidence())
    assert undeclared_failed["status"] == "FAILED"
    v1 = apply_implementation_checks(agent_result("COMPLETED", checks=[check(id="authorization-invariant")]),
                                     ExpectedEvidence(("authorization-invariant",)))
    assert v1["status"] == "COMPLETED"
    absent = apply_implementation_checks(agent_result("COMPLETED"), ExpectedEvidence(("authorization-invariant",)))
    assert absent["status"] == "FAILED" and "required check missing: authorization-invariant" in absent["blockers"]


def test_required_checks_round_trip_through_description_lines():
    text = embed_evidence("Body", required_checks=["authorization-invariant", "repository-contract"])
    assert metadata_evidence({}, text)["required_checks"] == ["authorization-invariant", "repository-contract"]
    opted = embed_evidence("Body", implementation_verification="not_required")
    assert metadata_evidence({}, opted)["implementation_verification"] == "not_required"
    assert expected_evidence(metadata_evidence({}, text)).required_checks == (
        "authorization-invariant", "repository-contract")


def test_completed_with_a_failed_or_inconclusive_check_is_downgraded():
    failed = agent_result("COMPLETED", checks=[check(status="failed", failure_class="IN_SCOPE_REGRESSION", summary="broke")])
    inconclusive = agent_result("COMPLETED", checks=[check(status="inconclusive", failure_class="UNKNOWN", summary="no baseline")])
    failed_out = apply_implementation_checks(parse_execute_result(failed))
    inconclusive_out = apply_implementation_checks(parse_execute_result(inconclusive))
    assert failed_out["status"] == "FAILED" and "implementation check failed: broke" in failed_out["blockers"]
    assert inconclusive_out["status"] == "FAILED" and "inconclusive: no baseline" in inconclusive_out["blockers"][-1]
    assert apply_implementation_checks(agent_result("BLOCKED", checks=[check(status="failed", failure_class="UNKNOWN")]))["status"] == "BLOCKED"


# --- verification (pure) ---------------------------------------------------------------------------------

def verify(result, actual, ignored=(), root=Path("/repo")):
    return verify_changes(result, actual, lambda p: p in ignored, root)


def test_unchecked_tree_changes_nothing():
    result = agent_result("COMPLETED", changed_files=["a.py"])
    out, v = verify(result, None)
    assert out is result and v.report() == {"checked": False, "reason": v.report()["reason"]}


def test_completed_with_an_unchanged_tree_is_downgraded():
    out, _ = verify(agent_result("COMPLETED"), set())
    assert out["status"] == "FAILED" and "nothing in the working tree changed" in out["blockers"][-1]


def test_claimed_file_that_did_not_change_is_downgraded():
    out, v = verify(agent_result("COMPLETED", changed_files=["a.py", "ghost.py"]), {"a.py"})
    assert out["status"] == "FAILED" and "ghost.py" in out["blockers"][-1]
    assert v.unverified_claims == ["ghost.py"]


def test_paths_are_normalized_and_directories_cover_their_contents():
    claimed = ["./src/a.py", "src\\b.py", "/repo/docs/", "pkg"]
    out, v = verify(agent_result("COMPLETED", changed_files=claimed),
                    {"src/a.py", "src/b.py", "docs/x.md", "pkg/m.py", "uv.lock"})
    assert out["status"] == "COMPLETED"
    assert v.unreported == ["uv.lock"]  # reported, never a reason to fail


def test_ignored_claims_are_not_checkable_and_do_not_fail():
    out, v = verify(agent_result("COMPLETED", changed_files=["a.py", "build/out.js"]), {"a.py"}, ignored={"build/out.js"})
    assert out["status"] == "COMPLETED" and v.ignored_claims == ["build/out.js"]


def test_non_completed_results_are_reported_but_not_changed():
    result = agent_result("BLOCKED", blockers=["pick db"], changed_files=["ghost.py"])
    out, v = verify(result, set())
    assert out is result and v.unverified_claims == ["ghost.py"]


# --- worktree snapshots (real git) ------------------------------------------------------------------------

@needs_git
def test_snapshot_sees_edits_new_files_deletions_and_commits_without_touching_the_index(tmp_path):
    init_repo(tmp_path)
    (tmp_path / ".gitignore").write_text("ignored/\n")
    (tmp_path / "kept.py").write_text("1")
    (tmp_path / "gone.py").write_text("1")
    (tmp_path / "dirty.py").write_text("1")
    git(tmp_path, "add", ".")
    git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "base")
    (tmp_path / "dirty.py").write_text("already dirty before the run")

    before = worktree.snapshot(tmp_path)
    (tmp_path / "dirty.py").write_text("changed again by the agent")
    (tmp_path / "gone.py").unlink()
    (tmp_path / "new.py").write_text("1")
    (tmp_path / "ignored").mkdir()
    (tmp_path / "ignored" / "x").write_text("1")
    (tmp_path / "committed.py").write_text("1")
    git(tmp_path, "add", "committed.py")
    git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "agent")
    after = worktree.snapshot(tmp_path)

    assert worktree.changed_paths(tmp_path, before, after) == {"dirty.py", "gone.py", "new.py", "committed.py"}
    assert worktree.is_ignored(tmp_path, "ignored/x") and not worktree.is_ignored(tmp_path, "new.py")
    status = git(tmp_path, "status", "--porcelain")  # the real index was never written to
    assert " M dirty.py" in status and "?? new.py" in status and " D gone.py" in status


@needs_git
def test_snapshot_of_a_subdirectory_reports_paths_relative_to_it(tmp_path):
    init_repo(tmp_path)
    sub = tmp_path / "app"
    sub.mkdir()
    before = worktree.snapshot(sub)
    (sub / "a.py").write_text("1")
    (tmp_path / "outside.py").write_text("1")
    assert worktree.changed_paths(sub, before, worktree.snapshot(sub)) == {"a.py"}


def test_snapshot_outside_git_is_none(tmp_path):
    assert worktree.snapshot(tmp_path) is None
    assert worktree.changed_paths(tmp_path, None, None) is None


# --- runner integration -----------------------------------------------------------------------------------

@pytest.fixture
def git_runner(project, load_store, monkeypatch):
    """The installed runner over a git project, with a fake agent that edits files as scripted."""
    import providers
    import run_workflow
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    init_repo(project)
    git(project, "add", ".")
    git(project, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "harness")
    monkeypatch.setattr(run_workflow, "ROOT", project)
    monkeypatch.setattr(run_workflow, "RUNTIME", project / ".ae-sdlc-runtime" / "runs")
    monkeypatch.setattr(run_workflow, "SCHEMA", project / ".ae-sdlc" / "schemas" / "execute-result.schema.json")
    plan: dict = {"writes": [], "result": agent_result("COMPLETED", summary="ok")}

    def fake_run(skill, args, tail, schema, model, background=False):
        for rel in plan["writes"]:
            (project / rel).parent.mkdir(parents=True, exist_ok=True)
            (project / rel).write_text("agent wrote this")
        return 0, plan["result"]

    monkeypatch.setattr(providers, "resolve", lambda n=None: "fake")
    monkeypatch.setattr(providers, "load", lambda n: types.SimpleNamespace(run=fake_run, check_cli=lambda: None))
    return types.SimpleNamespace(main=run_workflow.main, plan=plan, project=project)


def _report(project: Path) -> dict:
    return json.loads(next((project / ".ae-sdlc-runtime" / "runs").glob("*-nightly/report.json")).read_text())


def test_runner_accepts_a_completed_result_that_matches_the_tree(git_runner, project, load_store):
    write_spec(project, "SPEC-001")
    git(project, "add", ".")
    git(project, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "spec")
    git_runner.plan.update(writes=["src/app.py", "uv.lock"],
                           result=agent_result("COMPLETED", summary="ok", changed_files=["src/app.py"]))
    assert git_runner.main(["nightly", "SPEC-001"]) == 0
    assert load_store.WorkStore(project).get("SPEC-001").status == "DONE"
    verification = _report(project)["completed"][0]["verification"]
    assert verification == {"checked": True, "actual_changes": 2, "unreported": ["uv.lock"]}


def test_runner_blocks_a_completed_result_with_no_changes(git_runner, project, load_store):
    write_spec(project, "SPEC-001")
    git_runner.plan["result"] = agent_result("COMPLETED", summary="ok", changed_files=["src/app.py"])
    assert git_runner.main(["nightly", "SPEC-001"]) == 1
    spec = load_store.WorkStore(project).get("SPEC-001")
    assert spec.status == "BLOCKED"
    failed = _report(project)["failed"][0]
    assert "nothing in the working tree changed" in failed["reason"] and failed["verification"]["unverified_claims"] == ["src/app.py"]


def test_runner_records_implementation_checks(git_runner, project, load_store):
    write_spec(project, "SPEC-001")
    git(project, "add", ".")
    git(project, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "spec")
    checks = [check()]
    git_runner.plan.update(writes=["src/app.py"], result=agent_result(
        "COMPLETED", summary="ok", changed_files=["src/app.py"], checks=checks,
        pending_stages=["release_qualification"]))
    assert git_runner.main(["nightly", "SPEC-001"]) == 0
    assert load_store.WorkStore(project).get("SPEC-001").status == "DONE"
    entry = _report(project)["completed"][0]
    assert entry["checks"] == checks and entry["pending_stages"] == ["release_qualification"]


def test_runner_refuses_completed_without_the_spec_required_check(git_runner, project, load_store):
    write_spec(project, "SPEC-001", extra='required_checks: ["authorization-invariant", "repository-contract"]')
    git(project, "add", ".")
    git(project, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "spec")
    git_runner.plan.update(writes=["src/app.py"], result=agent_result(
        "COMPLETED", summary="ok", changed_files=["src/app.py"],
        checks=[check(id="authorization-invariant")]))
    assert git_runner.main(["nightly", "SPEC-001"]) == 1
    assert load_store.WorkStore(project).get("SPEC-001").status == "BLOCKED"
    assert "required check missing: repository-contract" in _report(project)["failed"][0]["reason"]


def test_runner_accepts_completed_when_every_required_check_passed(git_runner, project, load_store):
    write_spec(project, "SPEC-001", extra='required_checks: ["authorization-invariant"]')
    git(project, "add", ".")
    git(project, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "spec")
    checks = [check(id="authorization-invariant")]
    git_runner.plan.update(writes=["src/app.py"], result=agent_result(
        "COMPLETED", summary="ok", changed_files=["src/app.py"], checks=checks))
    assert git_runner.main(["nightly", "SPEC-001"]) == 0
    assert load_store.WorkStore(project).get("SPEC-001").status == "DONE"
    assert _report(project)["completed"][0]["checks"] == checks


def test_runner_blocks_pending_evidence_even_when_the_spec_requires_none(git_runner, project, load_store):
    write_spec(project, "SPEC-001")
    git(project, "add", ".")
    git(project, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "spec")
    git_runner.plan.update(writes=["src/app.py"], result=v2_result("PENDING"))
    assert git_runner.main(["nightly", "SPEC-001"]) == 1
    assert "implementation check pending: implementation evidence" in _report(project)["failed"][0]["reason"]


def test_runner_blocks_a_completed_result_whose_implementation_check_failed(git_runner, project, load_store):
    write_spec(project, "SPEC-001")
    git(project, "add", ".")
    git(project, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "spec")
    checks = [check(status="failed", summary="contract broke", failure_class="IN_SCOPE_REGRESSION")]
    git_runner.plan.update(writes=["src/app.py"], result=agent_result(
        "COMPLETED", summary="ok", changed_files=["src/app.py"], checks=checks))
    assert git_runner.main(["nightly", "SPEC-001"]) == 1
    assert load_store.WorkStore(project).get("SPEC-001").status == "BLOCKED"
    failed = _report(project)["failed"][0]
    assert failed["checks"] == checks and "implementation check failed: contract broke" in failed["reason"]


def test_runner_blocks_an_invalid_result_from_a_prompt_only_provider(git_runner, project, load_store):
    write_spec(project, "SPEC-001")
    git_runner.plan["result"] = {"status": "DONE", "summary": "trust me"}
    assert git_runner.main(["nightly", "SPEC-001"]) == 1
    assert load_store.WorkStore(project).get("SPEC-001").status == "BLOCKED"
    failed = _report(project)["failed"][0]
    assert "invalid structured result" in failed["reason"] and "status must be one of" in failed["reason"]
    raw = next((project / ".ae-sdlc-runtime" / "runs").glob("*-nightly/SPEC-001.json"))
    assert json.loads(raw.read_text()) == {"status": "DONE", "summary": "trust me"}  # kept for debugging
