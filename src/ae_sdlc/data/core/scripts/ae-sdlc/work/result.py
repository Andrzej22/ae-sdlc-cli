"""The execute-work result contract: strict parsing and a check of the agent's claims against the working tree.

Only some agent CLIs enforce `execute-result.schema.json` themselves; Cursor and opencode only see it in the
prompt. The runner therefore validates every result here, the same way for every provider, and fails closed:
an invalid result becomes FAILED, never DONE. Validation is hand-written because the installed runtime is
standard-library only; a test keeps it in step with the schema file.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .models import RunOutcome, VerificationStatus

REQUIRED = ("status", "work_items", "changed_files", "command_run", "blockers", "summary", "comments")
OPTIONAL = ("checks", "pending_stages", "remediation_rounds_used", "schema_version")
V2_REQUIRED = ("schema_version", "status", "work_items", "changed_files", "blockers", "summary", "comments",
               "verification", "failures")
V2_OPTIONAL = ("pending_stages", "remediation_rounds_used", "evidence_source")
_STRING_LISTS = ("work_items", "changed_files", "blockers")
_COMMENT_KEYS = frozenset({"work_item_id", "text"})
_CHECK_KEYS = frozenset({"id", "stage", "status", "summary", "command", "failure_class", "evidence"})
_CHECK_REQUIRED = frozenset({"stage", "status", "summary", "command"})
_CHECK_ID = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-")
_V2_CHECK_KEYS = frozenset({"id", "command", "status", "exit_code", "summary", "failure_class", "evidence", "evidence_source"})
_V2_CHECK_REQUIRED = frozenset({"id", "status"})
_STATUS_WORDS = {
    "passed": VerificationStatus.PASSED, "failed": VerificationStatus.FAILED,
    "inconclusive": VerificationStatus.INCONCLUSIVE, "pending": VerificationStatus.PENDING,
    "not_required": VerificationStatus.NOT_REQUIRED, "stale": VerificationStatus.STALE,
    **{item.value: item for item in VerificationStatus},
}
_FAILURE_CLASSES = frozenset({
    "IN_SCOPE_REGRESSION", "OUT_OF_SCOPE_REGRESSION", "PRE_EXISTING_FAILURE", "MODEL_VARIANCE",
    "EVALUATOR_DEFECT", "STALE_EVIDENCE", "INFRASTRUCTURE_FAILURE", "UNKNOWN",
})
_EVIDENCE_REQUIRED = frozenset({"PRE_EXISTING_FAILURE", "MODEL_VARIANCE"})
_PENDING_STAGES = frozenset({"batch_validation", "release_qualification"})
_MAX_LISTED = 20


def failed_result(reason: str, summary: str = "") -> dict:
    return {"status": RunOutcome.FAILED.value, "work_items": [], "changed_files": [], "command_run": None,
            "blockers": [reason], "summary": summary, "comments": []}


def evidence_problems(raw: dict) -> list[str]:
    """Problems in the optional implementation evidence. Absent fields are valid."""
    problems: list[str] = []
    if "checks" in raw:
        problems += _check_problems(raw["checks"])
    if "pending_stages" in raw:
        problems += _pending_problems(raw["pending_stages"])
    if "remediation_rounds_used" in raw:
        problems += _rounds_problems(raw["remediation_rounds_used"])
    return problems


def _check_problems(checks: object) -> list[str]:
    if not isinstance(checks, list):
        return ["checks must be a list of implementation check objects"]
    problems = []
    for index, check in enumerate(checks):
        where = f"checks[{index}]"
        if not isinstance(check, dict) or not _CHECK_REQUIRED <= set(check) <= _CHECK_KEYS:
            problems.append(f"{where} must be an implementation check object")
            continue
        if check["stage"] != "implementation":
            problems.append(f"{where}.stage must be implementation")
        if "id" in check and (not isinstance(check["id"], str) or not check["id"] or not set(check["id"]) <= _CHECK_ID):
            problems.append(f"{where}.id must be a token of letters, digits, '.', '_' or '-'")
        status = check["status"]
        if status not in {"passed", "failed", "inconclusive"}:
            problems.append(f"{where}.status must be passed, failed, or inconclusive")
        if not isinstance(check["summary"], str):
            problems.append(f"{where}.summary must be a string")
        if not (check["command"] is None or isinstance(check["command"], str)):
            problems.append(f"{where}.command must be a string or null")
        failure = check.get("failure_class")
        if "failure_class" in check and failure is not None and failure not in _FAILURE_CLASSES:
            problems.append(f"{where}.failure_class is not a known class")
        if status in {"failed", "inconclusive"} and failure not in _FAILURE_CLASSES:
            problems.append(f"{where}.failure_class is required when the check did not pass")
        if status == "passed" and failure is not None:
            problems.append(f"{where}.failure_class must be null when the check passed")
        evidence = check.get("evidence")
        if "evidence" in check and evidence is not None and not isinstance(evidence, str):
            problems.append(f"{where}.evidence must be a string or null")
        if failure in _EVIDENCE_REQUIRED and not (isinstance(evidence, str) and evidence.strip()):
            problems.append(f"{where}.evidence is required for {failure}")
    return problems


def _rounds_problems(rounds: object) -> list[str]:
    if rounds is not None and (isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 0):
        return ["remediation_rounds_used must be a non-negative integer or null"]
    return []


def _pending_problems(stages: object) -> list[str]:
    if not isinstance(stages, list) or not all(isinstance(stage, str) and stage in _PENDING_STAGES for stage in stages):
        return ["pending_stages must be a list of batch_validation and release_qualification"]
    return []


@dataclass(frozen=True)
class ExpectedEvidence:
    """The implementation evidence a spec demands. An empty value is not permission to skip it.

    `not_required` is the spec's explicit allowance. `required_checks` are the ids the result must
    report as passed. Setting both is a conflict. These are ids, not commands: the runner compares
    the agent's report with them and does not watch the session's shell.
    """

    required_checks: tuple[str, ...] = ()
    not_required: bool = False

    @property
    def conflict(self) -> bool:
        return self.not_required and bool(self.required_checks)

    @property
    def declared(self) -> bool:
        return self.not_required or bool(self.required_checks)


def expected_evidence(metadata: dict | None) -> ExpectedEvidence:
    """Read implementation evidence from a work item's metadata. Description lines are already copied there."""
    metadata = metadata or {}
    raw = metadata.get("required_checks") or []
    if isinstance(raw, str):
        raw = [part.strip() for part in raw.split(",")]
    ids = tuple(dict.fromkeys(item for item in raw if isinstance(item, str) and item))
    return ExpectedEvidence(ids, metadata.get("implementation_verification") == "not_required")


_REFUSING = frozenset({
    VerificationStatus.FAILED, VerificationStatus.INCONCLUSIVE,
    VerificationStatus.PENDING, VerificationStatus.STALE,
})


def _reported_checks(result: dict) -> list[dict]:
    checks = [check for check in result.get("checks") or [] if isinstance(check, dict)]
    verification = result.get("verification")
    if isinstance(verification, dict):
        checks.extend(check for check in verification.get("checks") or [] if isinstance(check, dict))
    return checks


def _implementation_state(result: dict) -> VerificationStatus | None:
    verification = result.get("verification")
    if not isinstance(verification, dict):
        return None
    return _STATUS_WORDS.get(str(verification.get("implementation")))


def _check_status(check: dict) -> VerificationStatus | None:
    return _STATUS_WORDS.get(str(check.get("status")))


def _state_reasons(checks: list[dict], implementation: VerificationStatus | None) -> list[str]:
    reasons = [
        f"implementation check {status.value.lower()}: {check.get('summary') or 'no summary'}"
        for check in checks if (status := _check_status(check)) in _REFUSING
    ]
    if implementation in _REFUSING:
        reasons.append(f"implementation check {implementation.value.lower()}: implementation evidence")
    return reasons


def _coverage_reasons(checks: list[dict], expected: ExpectedEvidence) -> list[str]:
    """Name required ids that have no passed report. A refused check is already named elsewhere."""
    reasons = []
    for check_id in expected.required_checks:
        present = [check for check in checks if check.get("id") == check_id]
        if not present:
            reasons.append(f"required check missing: {check_id}")
            continue
        if any(_check_status(check) == VerificationStatus.PASSED for check in present):
            continue
        status = _check_status(present[0])
        if status not in _REFUSING:
            reasons.append(f"required check {check_id} is {(status.value if status else 'invalid').lower()}")
    return reasons


def _expectation_reasons(checks: list[dict], implementation: VerificationStatus | None,
                         expected: ExpectedEvidence | None) -> list[str]:
    passed = any(_check_status(check) == VerificationStatus.PASSED for check in checks)
    if expected is not None and expected.conflict:
        return ["spec declares required checks and not_required"]
    if implementation == VerificationStatus.NOT_REQUIRED:
        if expected is not None and expected.not_required:
            return []
        if expected is not None and expected.required_checks:
            return ["implementation evidence is NOT_REQUIRED, but the spec requires checks"]
        return ["implementation evidence is NOT_REQUIRED, but the spec does not allow it"]
    if expected is None:
        if implementation in _REFUSING or passed or any(_check_status(check) in _REFUSING for check in checks):
            return []
        return ["implementation evidence is missing"]
    if not expected.declared:
        return ["spec does not declare required implementation checks"]
    if expected.not_required:
        return []
    return _coverage_reasons(checks, expected)


def apply_implementation_checks(result: dict, expected: ExpectedEvidence | None = None) -> dict:
    """Turn COMPLETED into FAILED when the implementation evidence does not hold.

    Schema validation only checks the shape. This checks the meaning against the spec's expected
    evidence. Without `expected`, a pending, stale, failed, or inconclusive state is refused, and so
    is a COMPLETED result that reports no passing check. Callers that have the spec pass `expected`:
    NOT_REQUIRED is accepted only when the spec says so, and every required id must be reported passed.
    Check records stay agent-reported. `exit_code` is not runner evidence and does not decide this.
    """
    if result.get("status") != RunOutcome.COMPLETED:
        return result
    checks = _reported_checks(result)
    implementation = _implementation_state(result)
    reasons = _state_reasons(checks, implementation) + _expectation_reasons(checks, implementation, expected)
    if not reasons:
        return result
    unique = list(dict.fromkeys(reasons))
    return {**result, "status": RunOutcome.FAILED.value, "blockers": [*result.get("blockers", []), *unique]}


def _problems(raw: object) -> list[str]:
    if not isinstance(raw, dict):
        return ["the result is not a JSON object"]
    version = raw.get("schema_version", 1)
    if version == 2:
        return _problems_v2(raw)
    if version != 1:
        return ["schema_version must be 1 or 2"]
    problems = [f"missing field: {k}" for k in REQUIRED if k not in raw]
    problems += [f"unexpected field: {k}" for k in sorted(set(raw) - set(REQUIRED) - set(OPTIONAL))]
    problems += evidence_problems(raw)
    problems += _common_problems(raw)
    return problems


def _problems_v2(raw: dict) -> list[str]:
    problems = [f"missing field: {k}" for k in V2_REQUIRED if k not in raw]
    problems += [f"unexpected field: {k}" for k in sorted(set(raw) - set(V2_REQUIRED) - set(V2_OPTIONAL))]
    if raw.get("schema_version") != 2:
        problems.append("schema_version must be 2")
    if "evidence_source" in raw and raw["evidence_source"] != "agent":
        problems.append("evidence_source on an execute result must be agent")
    problems += _common_problems(raw)
    if "failures" in raw and not (isinstance(raw["failures"], list) and all(isinstance(item, str) for item in raw["failures"])):
        problems.append("failures must be a list of strings")
    if "verification" in raw:
        problems += _verification_problems(raw["verification"])
    return problems


def _common_problems(raw: dict) -> list[str]:
    problems = []
    if "status" in raw and raw["status"] not in set(RunOutcome):
        problems.append(f"status must be one of {', '.join(RunOutcome)}")
    for key in _STRING_LISTS:
        if key in raw and not (isinstance(raw[key], list) and all(isinstance(v, str) for v in raw[key])):
            problems.append(f"{key} must be a list of strings")
    if "command_run" in raw and not (raw["command_run"] is None or isinstance(raw["command_run"], str)):
        problems.append("command_run must be a string or null")
    if "summary" in raw and not isinstance(raw["summary"], str):
        problems.append("summary must be a string")
    comments = raw.get("comments", [])
    if "comments" in raw and (not isinstance(comments, list) or not all(
            isinstance(c, dict) and set(c) == _COMMENT_KEYS and all(isinstance(v, str) for v in c.values())
            for c in comments)):
        problems.append("comments must be a list of {work_item_id, text} string objects")
    return problems


def _verification_problems(verification: object) -> list[str]:
    if not isinstance(verification, dict):
        return ["verification must be an object"]
    allowed = {"implementation", "checks"}
    problems = [f"verification unexpected field: {key}" for key in sorted(set(verification) - allowed)]
    if "implementation" not in verification:
        problems.append("missing field: verification.implementation")
    elif verification["implementation"] not in _STATUS_WORDS:
        problems.append("verification.implementation must be a verification status")
    checks = verification.get("checks", [])
    if "checks" in verification and not isinstance(checks, list):
        problems.append("verification.checks must be a list")
        return problems
    for index, check in enumerate(checks if isinstance(checks, list) else []):
        problems += _v2_check_problems(check, f"verification.checks[{index}]")
    return problems


def _v2_check_problems(check: object, where: str) -> list[str]:
    if not isinstance(check, dict) or not _V2_CHECK_REQUIRED <= set(check) <= _V2_CHECK_KEYS:
        return [f"{where} must be a verification check"]
    problems = []
    if not isinstance(check["id"], str) or not check["id"] or not set(check["id"]) <= set(
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-"):
        problems.append(f"{where}.id must be a token of letters, digits, '.', '_' or '-'")
    status = _STATUS_WORDS.get(str(check["status"]))
    if status is None:
        problems.append(f"{where}.status must be a verification status")
    if "command" in check and not (check["command"] is None or isinstance(check["command"], str)):
        problems.append(f"{where}.command must be a string or null")
    if "exit_code" in check and check["exit_code"] is not None and (
            isinstance(check["exit_code"], bool) or not isinstance(check["exit_code"], int)):
        problems.append(f"{where}.exit_code must be an integer or null")
    if "summary" in check and not isinstance(check["summary"], str):
        problems.append(f"{where}.summary must be a string")
    if "evidence_source" in check and check["evidence_source"] != "agent":
        problems.append(f"{where}.evidence_source must be agent")
    failure = check.get("failure_class")
    if "failure_class" in check and failure is not None and failure not in _FAILURE_CLASSES:
        problems.append(f"{where}.failure_class is not a known class")
    if status in {VerificationStatus.FAILED, VerificationStatus.INCONCLUSIVE} and failure not in _FAILURE_CLASSES:
        problems.append(f"{where}.failure_class is required when the check did not pass")
    if status == VerificationStatus.PASSED and failure is not None:
        problems.append(f"{where}.failure_class must be null when the check passed")
    evidence = check.get("evidence")
    if "evidence" in check and evidence is not None and not isinstance(evidence, str):
        problems.append(f"{where}.evidence must be a string or null")
    if failure in _EVIDENCE_REQUIRED and not (isinstance(evidence, str) and evidence.strip()):
        problems.append(f"{where}.evidence is required for {failure}")
    return problems


class InvalidResult(ValueError):
    """The agent's result does not satisfy the execute-result schema."""


def parse_execute_result(raw: object) -> dict:
    """Return the result if it satisfies schema v1 or v2; otherwise raise InvalidResult."""
    problems = _problems(raw)
    if problems:
        raise InvalidResult("invalid structured result: " + "; ".join(problems))
    if isinstance(raw, dict) and raw.get("schema_version") == 2:
        return _normalize_v2(raw)
    return dict(raw)  # type: ignore[arg-type]  # validated above


def coerce_execute_result(raw: object) -> dict:
    """Parse a finish payload with the runner's rules.

    Interactive finish used to omit bookkeeping fields. Those still default, so an old result file
    finishes, but check evidence is judged by the same parser as a headless run.
    """
    if not isinstance(raw, dict):
        raise InvalidResult("the result is not a JSON object")
    if raw.get("schema_version") == 2:
        return parse_execute_result(raw)
    filled = dict(raw)
    for key, value in (("work_items", []), ("changed_files", []), ("command_run", None),
                       ("blockers", []), ("summary", ""), ("comments", [])):
        filled.setdefault(key, value)
    return parse_execute_result(filled)


def _normalize_v2(raw: dict) -> dict:
    verification = dict(raw["verification"])
    verification["implementation"] = _STATUS_WORDS[str(verification["implementation"])].value
    verification["checks"] = [_normalize_v2_check(check) for check in verification.get("checks", [])]
    return {**raw, "evidence_source": "agent", "verification": verification}


def _normalize_v2_check(check: dict) -> dict:
    normalized = dict(check)
    normalized["status"] = _STATUS_WORDS[str(check["status"])].value
    normalized["evidence_source"] = "agent"
    return normalized


def _normalize(path: str, root: Path) -> str:
    """Turn `./src/a.py`, `src\\a.py` or `<root>/src/a.py` into the root-relative `src/a.py`."""
    text = path.strip().replace("\\", "/")
    p = PurePosixPath(text)
    if p.is_absolute():
        try:
            p = PurePosixPath(Path(text).resolve().relative_to(root.resolve()).as_posix())
        except ValueError:
            return text  # outside the project: cannot have changed inside it, so it stays unverified
    return "/".join(part for part in p.parts if part != ".").rstrip("/")


@dataclass
class Verification:
    """How the agent's `changed_files` compare with what actually changed while it ran."""
    checked: bool
    actual: set[str] = field(default_factory=set)
    unverified_claims: list[str] = field(default_factory=list)  # claimed, but did not change
    ignored_claims: list[str] = field(default_factory=list)     # claimed, but git ignores them: not checkable
    unreported: list[str] = field(default_factory=list)         # changed, but not claimed (reported only)

    def report(self) -> dict:
        if not self.checked:
            return {"checked": False, "reason": "not a git working tree; changed_files were not verified"}
        out: dict = {"checked": True, "actual_changes": len(self.actual)}
        for name in ("unverified_claims", "ignored_claims", "unreported"):
            values = getattr(self, name)
            if values:
                out[name] = values[:_MAX_LISTED] + ([f"... {len(values) - _MAX_LISTED} more"]
                                                    if len(values) > _MAX_LISTED else [])
        return out


def verify_changes(result: dict, actual: set[str] | None, is_ignored: Callable[[str], bool],
                   root: Path) -> tuple[dict, Verification]:
    """Check a parsed result against the paths that changed during the run.

    `actual` is None when the working tree could not be inspected: nothing is verified or changed then.
    A COMPLETED result is downgraded to FAILED when the tree did not change at all, or when it claims a
    file that did not change. Changes the agent did not list (lock files, generated code) are only reported.
    """
    if actual is None:
        return result, Verification(checked=False)
    claimed = {_normalize(p, root) for p in result["changed_files"]} - {""}
    ignored = sorted(p for p in claimed if is_ignored(p))
    def covers(claim: str, path: str) -> bool:  # a claimed directory covers what changed inside it
        return path == claim or path.startswith(claim + "/")
    unverified = sorted(c for c in claimed - set(ignored) if not any(covers(c, a) for a in actual))
    unreported = sorted(a for a in actual if not any(covers(c, a) for c in claimed))
    verification = Verification(True, actual, unverified, ignored, unreported)
    if result["status"] != RunOutcome.COMPLETED:
        return result, verification
    if not actual:
        reason = "reported COMPLETED, but nothing in the working tree changed during the run"
    elif unverified:
        reason = "reported changes to files that did not change: " + ", ".join(unverified[:_MAX_LISTED])
    else:
        return result, verification
    downgraded = {**result, "status": RunOutcome.FAILED.value, "blockers": [*result["blockers"], reason]}
    return downgraded, verification
