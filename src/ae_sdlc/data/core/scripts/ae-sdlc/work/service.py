"""Deterministic lifecycle rules: eligibility, start/finish, and status reporting."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .backend import InvalidInput, InvalidTransition, RevisionConflict, WorkBackend, WorkBackendError, WorkItemNotFound
from .checkpoints import requirements_met, spec_gate_met, status_summary_lines
from .models import SATISFIES_DEPENDENCY, RunOutcome, Status, WorkComment, WorkItem
from .pending import PendingUpdates
from .remediation import record_implementation_rounds
from .result import InvalidResult, apply_implementation_checks, coerce_execute_result, expected_evidence

_STATUS_ORDER = [Status.DRAFT, Status.READY, Status.IN_PROGRESS, Status.REVIEW, Status.BLOCKED, Status.DONE]
EXECUTION_FAILED_PREFIX = "Execution failed: "
# Exit codes of failures that may pass: credentials and availability. Anything else will not change.
_RETRYABLE_EXIT_CODES = {7, 8}


@dataclass
class ExecutionContext:
    item: WorkItem
    parent: WorkItem | None
    dependencies: list[WorkItem] = field(default_factory=list)
    comments: list[WorkComment] = field(default_factory=list)
    related: list[WorkItem] = field(default_factory=list)
    completion_status: str = Status.DONE  # where a COMPLETED run leaves the spec on this backend


@dataclass
class FinishedExecution:
    disposition: str  # "completed", "blocked" or "failed"
    detail: str
    target: str = Status.DONE
    blocker: str | None = None


def decide_outcome(exit_code: int, result: dict, fallback_reason: str,
                   completion_status: str = Status.DONE) -> FinishedExecution:
    """Only a successful COMPLETED run reaches completion_status; everything else is BLOCKED, with its cause kept.

    completion_status is DONE, or REVIEW on a backend with a review step.

    A product blocker carries the agent's reason. A failed run also ends BLOCKED, on every backend,
    so that nothing repeats it automatically, but its reason says that the execution failed.
    """
    outcome = result.get("status")
    if exit_code == 0 and outcome == RunOutcome.COMPLETED:
        return FinishedExecution("completed", result.get("summary", ""), completion_status)
    needs_decision = outcome in {RunOutcome.BLOCKED, RunOutcome.NEEDS_INPUT}
    default = "needs input" if needs_decision else fallback_reason
    reason = "; ".join(result.get("blockers") or []) or result.get("summary") or default
    if not needs_decision:
        reason = f"{EXECUTION_FAILED_PREFIX}{reason}"
    return FinishedExecution("blocked" if needs_decision else "failed", reason, Status.BLOCKED, reason)


class WorkService:
    def __init__(self, backend: WorkBackend, root: Path | None = None):
        self.backend = backend
        self.root = root
        self.pending = PendingUpdates(root) if root else None

    @property
    def completion_status(self) -> str:
        """DONE, or REVIEW when the backend's workflow has a review step."""
        return Status.REVIEW if getattr(self.backend, "supports_review", False) else Status.DONE

    def _dependency_done(self, work_id: str) -> bool:
        try:
            return self.backend.get(work_id).status in SATISFIES_DEPENDENCY
        except WorkItemNotFound:
            return False

    def _gate(self, spec: WorkItem) -> str:
        gate = spec.metadata.get("dependency_gate") or "implementation"
        return gate if gate in {"implementation", "validation", "qualification"} else "implementation"

    def _dependency_satisfied(self, spec: WorkItem, dependency_id: str) -> bool:
        """DONE or REVIEW is enough, unless this spec asks for validation or qualification evidence."""
        if not self._dependency_done(dependency_id):
            return False
        gate = self._gate(spec)
        if gate == "implementation":
            return True
        return spec_gate_met(self.root, dependency_id, gate)

    def eligible_specs(self, scope: str, status: str = Status.READY) -> list[WorkItem]:
        specs = self.backend.list_specs(scope, status=status)
        return [s for s in specs if all(self._dependency_satisfied(s, d) for d in s.dependencies)]

    def prepare_execution_context(self, work_id: str, comment_limit: int | None = None) -> ExecutionContext:
        item = self.backend.get(work_id)
        return ExecutionContext(
            item=item,
            parent=self.backend.get(item.parent_id) if item.parent_id else None,
            dependencies=self.backend.get_dependencies(work_id),
            comments=self.backend.get_comments(work_id, comment_limit),
            related=self.backend.get_related(work_id),
        )

    def start_execution(self, work_id: str) -> WorkItem:
        return self.backend.transition(work_id, Status.IN_PROGRESS)

    def finish_execution(self, work_id: str, exit_code: int, result: dict, fallback_reason: str) -> FinishedExecution:
        """Apply an agent result to the tracker."""
        finished = decide_outcome(exit_code, result, fallback_reason, self.completion_status)
        self.backend.transition(work_id, finished.target, blocker=finished.blocker)
        return finished

    def claim_execution(self, listed: WorkItem, comment_limit: int | None = None) -> ExecutionContext:
        """Re-read a spec the runner selected and start it, unless it changed since it was listed.

        This narrows the window between two runners and does not close it: a tracker status change
        is not a compare-and-swap, so the single-runner rule is what actually prevents a double run.
        """
        context = self.prepare_execution_context(listed.id, comment_limit)
        context.completion_status = self.completion_status
        item = context.item
        if item.status != listed.status:
            raise InvalidTransition(f"{item.id} is now {item.status}, not {listed.status}")
        if listed.revision and item.revision and listed.revision != item.revision:
            raise RevisionConflict(f"{item.id} changed after it was selected")
        self._require_dependencies_done(context)
        context.item = self.start_execution(item.id)
        return context

    def _require_dependencies_done(self, context: ExecutionContext) -> None:
        unmet = [d for d in context.item.dependencies if not self._dependency_satisfied(context.item, d)]
        if not unmet:
            return
        gate = self._gate(context.item)
        if gate == "implementation":
            detail = "not DONE or in REVIEW"
        else:
            detail = f"not {gate}-ready"
        raise InvalidTransition(f"{context.item.id} is waiting for dependencies that are {detail}: {', '.join(unmet)}")

    def apply_update(self, update: dict) -> list[dict]:
        """Apply an owed update and return the comments the tracker refused for good.

        Every step is safe to repeat: a status already confirmed is left alone, and comments carry
        dedupe keys. A refused comment is reported instead of keeping the status update pending.
        """
        item = self.backend.get(update["work_id"])
        target, blocker = update["target_status"], update.get("blocker")
        # A person may already have moved a spec on from REVIEW to DONE.
        reached = item.status == target or (target == Status.REVIEW and item.status == Status.DONE)
        if not reached or (blocker and item.blocker != blocker):
            if not reached and item.status not in update["allowed_from"]:
                raise InvalidTransition(f"{item.id} is {item.status}; expected one of {', '.join(update['allowed_from'])}")
            self.backend.transition(item.id, target, blocker=blocker)
        refused = []
        for comment in update.get("comments", []):
            try:
                self.backend.add_comment(comment["work_id"], comment["text"], comment["dedupe_key"])
            except WorkBackendError as exc:
                if exc.exit_code in _RETRYABLE_EXIT_CODES:
                    raise
                refused.append({"work_id": comment["work_id"], "reason": str(exc)})
        return refused

    def recover(self, work_id: str | None = None) -> dict:
        """Finish owed tracker updates. This never runs a coding agent."""
        recovered, remaining = [], []
        for update in self.pending.all():
            if work_id and update["work_id"] != work_id:
                continue
            try:
                refused = self.apply_update(update)
            except WorkBackendError as exc:
                remaining.append({"id": update["work_id"], "error": str(exc)})
                continue
            self.pending.remove(update["work_id"])
            recovered.append({"id": update["work_id"], "status": update["target_status"], "refused_comments": refused})
        return {"recovered": recovered, "remaining": remaining}

    def requeue(self, work_id: str) -> WorkItem:
        """Record the explicit decision to run a stopped spec again."""
        if self.pending.load(work_id):
            raise InvalidTransition(f"{work_id} has a finished run whose update is owed; run recover instead")
        item = self.backend.get(work_id)
        if item.kind != "spec" or item.status not in {Status.IN_PROGRESS, Status.BLOCKED}:
            raise InvalidTransition(f"{item.id} is {item.status}; only a stopped spec can be requeued")
        return self.backend.transition(item.id, Status.READY)

    def unblock(self, work_id: str) -> WorkItem:
        """Requeue a spec, but only a BLOCKED one: an IN_PROGRESS spec may still have an agent on it."""
        item = self.backend.get(work_id)
        if item.kind != "spec" or item.status != Status.BLOCKED:
            raise InvalidTransition(f"{item.id} is a {item.status} {item.kind}; only a BLOCKED spec can be unblocked")
        return self.requeue(item.id)

    def epic_progress(self, epic_id: str) -> dict:
        """Count an epic's specs. It is complete only when every spec is DONE and its exit evidence holds.

        An epic without exit_requirements is complete when every spec is DONE, as before.
        """
        epic = self.backend.get(epic_id)
        specs = self.backend.list_specs(epic_id)
        counts = Counter(str(s.status) for s in specs)
        total = sum(counts.values())
        requirements = [item for item in epic.metadata.get("exit_requirements") or [] if item in {"validation", "qualification"}]
        evidence = requirements_met(self.root, [s.id for s in specs], requirements) if requirements else True
        done = total > 0 and counts[Status.DONE] == total
        return {"id": epic_id, "total": total, "counts": dict(counts), "complete": done and evidence,
                "exit_requirements": requirements, "evidence_ready": evidence}

    def list_scope(self, scope: str, status: str | None = None, eligible: bool = False) -> list[WorkItem]:
        """Like list_specs, but a mistyped scope is an error rather than an empty result."""
        self.backend.get(scope)
        if eligible:
            return self.eligible_specs(scope, status or Status.READY)
        return self.backend.list_specs(scope, status=status)

    def begin_execution(self, work_id: str, comment_limit: int | None = None) -> tuple[ExecutionContext, bool]:
        """Validate a spec, move it to IN_PROGRESS and return (context, resumed).

        A spec already IN_PROGRESS is returned with resumed=True, so that a call whose response was
        lost can be repeated. Reading first means a failed read leaves the status untouched.
        """
        context = self.prepare_execution_context(work_id, comment_limit)
        item = context.item
        if item.kind != "spec":
            raise InvalidTransition(f"{item.id} is an {item.kind}; only a spec can be started")
        if self.pending and self.pending.load(item.id):
            raise InvalidTransition(f"{item.id} has a finished run whose update is owed; run ae-sdlc work recover")
        if item.status == Status.IN_PROGRESS:
            return context, True
        if item.status != Status.READY:
            detail = f": {item.blocker}" if item.blocker else ""
            raise InvalidTransition(f"{item.id} is {item.status}, not READY{detail}")
        self._require_dependencies_done(context)
        context.item = self.start_execution(item.id)
        return context, False

    def complete_execution(self, work_id: str, result: dict) -> tuple[WorkItem, FinishedExecution, bool]:
        """Apply a reported result to a started spec and return (item, finished, repeated).

        A spec already in the status this result leads to is left alone, so a retry is safe.
        """
        if not isinstance(result, dict):
            raise InvalidInput("the result must be a JSON object")
        try:
            parsed = coerce_execute_result(result)
        except InvalidResult as exc:
            raise InvalidInput(str(exc)) from None
        item = self.backend.get(work_id)
        result = apply_implementation_checks(parsed, expected_evidence(item.metadata))
        outcome = result.get("status")
        completed = outcome == RunOutcome.COMPLETED
        target = self.completion_status if completed else Status.BLOCKED
        reached = item.status == target or (completed and item.status == Status.DONE)  # DONE: moved on from REVIEW
        if reached:
            needs_decision = outcome in {RunOutcome.BLOCKED, RunOutcome.NEEDS_INPUT}
            disposition = "completed" if completed else "blocked" if needs_decision else "failed"
            return item, FinishedExecution(disposition, result.get("summary", "")), True
        if item.status != Status.IN_PROGRESS:
            raise InvalidTransition(f"{item.id} is {item.status}; only an IN_PROGRESS spec can be finished")
        finished = self.finish_execution(item.id, 0, result, fallback_reason=f"agent reported {outcome}")
        if self.pending is not None:
            record_implementation_rounds(self.pending.root, item.id, result)
        return self.backend.get(item.id), finished, False

    def _items_in_scope(self, scope: str | None) -> list[WorkItem]:
        if not scope:
            return self.backend.list_items()
        try:
            direct = self.backend.get(scope)
        except WorkItemNotFound:
            return []
        return [direct, *self.backend.list_specs(scope)] if direct.kind == "epic" else [direct]

    def status_lines(self, scope: str | None = None, only_status: str | None = None) -> list[str]:
        rows = self._items_in_scope(scope)
        if only_status:
            rows = [r for r in rows if r.status == only_status]
        if not rows:
            return ["No matching durable work found."]
        lines: list[str] = []
        for status in _STATUS_ORDER:
            group = [r for r in rows if r.status == status]
            if group:
                lines.append(status.value)
            for r in group:
                extra = f" deps={r.dependencies}" if r.dependencies else ""
                extra += f" blocker={r.blocker}" if r.blocker else ""
                extra += f" complexity={c}" if (c := r.metadata.get("complexity")) else ""
                lines.append(f"  {r.id} [{r.kind}] {r.title}{extra}")
        return lines

    def workflow_status_lines(self, scope: str | None = None) -> list[str]:
        """Checkpoint evidence for this scope. Empty until a checkpoint lists one of its specs."""
        if self.root is None:
            return []
        specs = [(item.id, item.status) for item in self._items_in_scope(scope) if item.kind == "spec"]
        return status_summary_lines(self.root, specs)
