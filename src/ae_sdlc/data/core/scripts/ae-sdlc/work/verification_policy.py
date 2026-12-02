"""Project verification policy. Commands come only from `.ae-sdlc/verification.toml`."""
from __future__ import annotations

import hashlib
import tomllib
from dataclasses import dataclass
from pathlib import Path

SCHEMA_VERSION = 1
DEFAULT_TIMEOUT = 900
DEFAULT_IMPLEMENTATION_ROUNDS = 3
DEFAULT_LIVE_ROUNDS = 1
DEFAULT_VALIDATION_ROUNDS = 2
DEFAULT_QUALIFICATION_ROUNDS = 1
DEFAULT_BATCH = 4

_TOP_LEVEL = frozenset({"schema_version", "implementation", "validation", "qualification"})
_IMPLEMENTATION_KEYS = frozenset({
    "require_scoped_verification", "require_diff_review",
    "max_remediation_rounds", "max_live_remediation_rounds",
})
_VALIDATION_KEYS = frozenset({"enabled", "max_specs_per_batch", "max_remediation_rounds", "checks"})
_QUALIFICATION_KEYS = frozenset({"enabled", "max_remediation_rounds", "checks"})
_CHECK_KEYS = frozenset({"id", "argv", "timeout_seconds", "required"})
_ID = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-")


@dataclass(frozen=True)
class Check:
    id: str
    argv: tuple[str, ...]
    timeout_seconds: int
    required: bool = True


@dataclass(frozen=True)
class ImplementationPolicy:
    require_scoped_verification: bool = True
    require_diff_review: bool = True
    max_remediation_rounds: int = DEFAULT_IMPLEMENTATION_ROUNDS
    max_live_remediation_rounds: int = DEFAULT_LIVE_ROUNDS


@dataclass(frozen=True)
class StagePolicy:
    enabled: bool = False
    max_remediation_rounds: int = 0
    max_specs_per_batch: int = DEFAULT_BATCH
    checks: tuple[Check, ...] = ()


@dataclass(frozen=True)
class VerificationPolicy:
    """A loaded policy. `valid` is false when the file cannot be trusted to name commands.

    A missing file is valid and disables both stages. That is not a pass: callers report
    `not_configured` when a stage was asked for and is off.
    """

    present: bool
    valid: bool
    error: str | None
    digest: str
    implementation: ImplementationPolicy
    validation: StagePolicy
    qualification: StagePolicy


def policy_path(root: Path) -> Path:
    return root / ".ae-sdlc" / "verification.toml"


def load_policy(root: Path) -> VerificationPolicy:
    path = policy_path(root)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return _policy(present=False, valid=True, error=None, digest="absent")
    except (OSError, UnicodeDecodeError) as exc:
        return _policy(present=True, valid=False, error=f"cannot read {path.name}: {exc}", digest="unreadable")
    digest = hashlib.sha256(text.encode()).hexdigest()
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        return _policy(present=True, valid=False, error=f"invalid TOML: {exc}", digest=digest)
    problems, implementation, validation, qualification = _parse(data)
    if problems:
        return _policy(present=True, valid=False, error="; ".join(problems), digest=digest,
                       implementation=implementation)
    return _policy(present=True, valid=True, error=None, digest=digest, implementation=implementation,
                   validation=validation, qualification=qualification)


def _policy(present: bool, valid: bool, error: str | None, digest: str,
            implementation: ImplementationPolicy | None = None,
            validation: StagePolicy | None = None, qualification: StagePolicy | None = None) -> VerificationPolicy:
    return VerificationPolicy(
        present=present, valid=valid, error=error, digest=digest,
        implementation=implementation or ImplementationPolicy(),
        validation=validation or StagePolicy(max_remediation_rounds=DEFAULT_VALIDATION_ROUNDS),
        qualification=qualification or StagePolicy(max_remediation_rounds=DEFAULT_QUALIFICATION_ROUNDS),
    )


def _parse(data: object) -> tuple[list[str], ImplementationPolicy, StagePolicy, StagePolicy]:
    if not isinstance(data, dict):
        return ["the policy must be a TOML table"], ImplementationPolicy(), StagePolicy(), StagePolicy()
    problems = [f"unknown field: {key}" for key in sorted(set(data) - _TOP_LEVEL)]
    version = data.get("schema_version")
    if version != SCHEMA_VERSION:
        problems.append(f"schema_version must be {SCHEMA_VERSION}")
    implementation, impl_problems = _implementation(data.get("implementation", {}))
    validation, val_problems = _stage("validation", data.get("validation", {}), DEFAULT_VALIDATION_ROUNDS, batch=True)
    qualification, qual_problems = _stage("qualification", data.get("qualification", {}), DEFAULT_QUALIFICATION_ROUNDS, batch=False)
    return [*problems, *impl_problems, *val_problems, *qual_problems], implementation, validation, qualification


def _implementation(raw: object) -> tuple[ImplementationPolicy, list[str]]:
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        return ImplementationPolicy(), ["[implementation] must be a table"]
    problems = _unknown("[implementation]", raw, _IMPLEMENTATION_KEYS)
    flags = {}
    for key in ("require_scoped_verification", "require_diff_review"):
        if key in raw:
            if not isinstance(raw[key], bool):
                problems.append(f"[implementation].{key} must be a boolean")
            else:
                flags[key] = raw[key]
    rounds = _int_field(raw, "[implementation]", "max_remediation_rounds", problems)
    live = _int_field(raw, "[implementation]", "max_live_remediation_rounds", problems)
    if rounds is not None:
        flags["max_remediation_rounds"] = rounds
    if live is not None:
        flags["max_live_remediation_rounds"] = live
    try:
        return ImplementationPolicy(**flags), problems
    except TypeError:
        return ImplementationPolicy(), problems


def _stage(name: str, raw: object, default_rounds: int, batch: bool) -> tuple[StagePolicy, list[str]]:
    label = f"[{name}]"
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        return StagePolicy(max_remediation_rounds=default_rounds), [f"{label} must be a table"]
    allowed = _VALIDATION_KEYS if batch else _QUALIFICATION_KEYS
    problems = _unknown(label, raw, allowed)
    enabled = raw.get("enabled", False)
    if not isinstance(enabled, bool):
        problems.append(f"{label}.enabled must be a boolean")
        enabled = False
    rounds = _int_field(raw, label, "max_remediation_rounds", problems)
    batch_size = DEFAULT_BATCH
    if batch:
        parsed = _int_field(raw, label, "max_specs_per_batch", problems, minimum=1)
        if parsed is not None:
            batch_size = parsed
    checks, check_problems = _checks(name, raw.get("checks", []), enabled)
    problems += check_problems
    if enabled and not checks and not check_problems:
        problems.append(f"{label}.checks must list at least one check when enabled is true")
    return StagePolicy(
        enabled=bool(enabled) and not problems,
        max_remediation_rounds=default_rounds if rounds is None else rounds,
        max_specs_per_batch=batch_size,
        checks=tuple(checks),
    ), problems


def _checks(stage: str, raw: object, enabled: bool) -> tuple[list[Check], list[str]]:
    label = f"[{stage}].checks"
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        return [], [f"{label} must be an array of tables"]
    problems: list[str] = []
    checks: list[Check] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        where = f"{label}[{index}]"
        if not isinstance(item, dict):
            problems.append(f"{where} must be a table")
            continue
        problems += _unknown(where, item, _CHECK_KEYS)
        check_id = item.get("id")
        if not isinstance(check_id, str) or not check_id or not set(check_id) <= _ID:
            problems.append(f"{where}.id must be a token of letters, digits, '.', '_' or '-'")
            check_id = None
        elif check_id in seen:
            problems.append(f"{where}.id is duplicated")
        else:
            seen.add(check_id)
        argv = item.get("argv")
        if not isinstance(argv, list) or not argv or not all(isinstance(part, str) and part for part in argv):
            problems.append(f"{where}.argv must be a non-empty array of strings")
            argv = None
        timeout = item.get("timeout_seconds", DEFAULT_TIMEOUT)
        if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout < 1:
            problems.append(f"{where}.timeout_seconds must be a positive integer")
            timeout = None
        required = item.get("required", True)
        if not isinstance(required, bool):
            problems.append(f"{where}.required must be a boolean")
            required = True
        if check_id and argv and timeout is not None and not any(_about(problem, where) for problem in problems):
            checks.append(Check(check_id, tuple(argv), timeout, required))
    if enabled and raw == []:
        return [], problems
    return checks, problems


def _about(problem: str, where: str) -> bool:
    """True when `problem` is about this check and not about checks[10] while where is checks[1]."""
    return problem.startswith(f"{where}.") or problem.startswith(f"{where} ")


def _unknown(label: str, raw: dict, allowed: frozenset[str]) -> list[str]:
    return [f"{label} unknown field: {key}" for key in sorted(set(raw) - allowed)]


def _int_field(raw: dict, label: str, key: str, problems: list[str], minimum: int = 0) -> int | None:
    if key not in raw:
        return None
    value = raw[key]
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        article = "positive" if minimum > 0 else "non-negative"
        problems.append(f"{label}.{key} must be a {article} integer")
        return None
    return value
