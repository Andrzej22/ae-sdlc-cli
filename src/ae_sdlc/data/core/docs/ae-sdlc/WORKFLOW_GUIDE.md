# Workflow operations guide

A workflow is a deterministic, sequential runner over existing READY specs, not an agent
that invents a plan and not a time-based scheduler. The spec is the executable unit.
The runner starts one fresh headless coding session per selected spec and owns tracker
transitions and checkpoint scheduling. All specs in a run share one checkout and one
selected provider/model. For background isolation, read [Security](SECURITY.md) first.

## Before the first run

1. Follow [Quickstart](QUICKSTART.md) and merge installation sidecars.
2. Install and authenticate the provider CLI in the execution environment.
3. Verify the active backend and permission/status mapping with backend doctor.
4. Prepare the specs, resolve blocking questions and inspect their acceptance criteria,
   dependency links and evidence declarations. Keep the selection status READY.
5. Configure actual product validation commands in verification.toml and try them
   directly. Qualification is optional and requires additional evidence.
6. Use an isolated Git checkout with a known HEAD, dedicated credentials, installed
   dependencies and required local services. Do not expose production infrastructure.
7. Choose a profile and start with one spec; inspect the report and diff before scaling.

Read-only preflight in the initialized checkout:

```bash
ae-sdlc validate
ae-sdlc backend show
ae-sdlc backend doctor
ae-sdlc status --ready EPIC-001
ae-sdlc work list EPIC-001 --status READY --eligible
git status --short
```

Replace EPIC-001 with the actual scope ID. For a standalone spec, use its ID.
For a pinned Linear project use the epic issue ID, not the project name.
validate checks the harness installation, not product tests or all policy semantics.
work list --eligible checks dependency gates; it is not a guarantee that a spec can be claimed later.

## Start a run

Inside a real, already configured isolation boundary:

```bash
AE_SDLC_SANDBOX=1 ae-sdlc --provider claude workflow nightly EPIC-001 --max-specs 1
```

--max-specs overrides the configured maximum (use a positive integer). Omit it for the
profile default; add --model with a provider-supported identifier if needed.
The runner reads .ae-sdlc/workflows/nightly.toml. It processes eligible specs once per
invocation. There is no global workflow timeout or auto-retry.
The sandbox environment variable is an attestation, not an isolation mechanism.
Without a declaration the runner warns and proceeds by default. Set
AE_SDLC_REQUIRE_SANDBOX=1 to opt into refusal; the existing --allow-unsandboxed
workflow flag explicitly overrides that opt-in policy.

## Execution and status

```text
Load profile, provider and backend; report isolation declaration, enforce opt-in policy, acquire checkout lock
  -> resume eligible pending checkpoint stage (or stop on current failed evidence)
  -> select next dependency-eligible READY spec
  -> re-read revision and dependencies; claim IN_PROGRESS
  -> pass authoritative spec, compact context and limits to a fresh coding session
  -> validate structured result and compare Git changes where available
  -> persist pending tracker update, then apply DONE / REVIEW / BLOCKED
  -> after a full batch: checkpoint, scheduled validation, qualification if due
  -> repeat until no eligible spec, attempt limit or stopping condition
  -> close remaining batch and final qualification when due
  -> update eligible epic and write run report
```

No second AE-SDLC implementation/review agent is launched per spec. Optional native
delegation (including scoped edits) may be used by the primary agent within its permissions.
The runner does not re-run the agent's reported implementation checks.
If a Git comparison is available it rejects COMPLETED when no files changed or when
a claimed non-ignored file did not change; unlisted changes are reported, not rejected.
An unavailable comparison is reported as unchecked, not independent proof.

| Agent result | Tracker result |
| --- | --- |
| Valid COMPLETED, exit 0, required evidence accepted | DONE, or REVIEW with an optional remote review mapping |
| NEEDS_INPUT or BLOCKED | BLOCKED with the reason |
| Failure, PARTIAL, invalid result, crash or missing required evidence | BLOCKED, recorded as failure |

DONE means implementation complete in the working tree, not reviewed, committed,
merged or qualified. The runner neither commits nor opens a PR.
A human moves REVIEW to DONE. A completed epic needs all specs DONE and any declared
exit_requirements satisfied. Independent specs still execute sequentially.

## Dependency gates

Local example (frontmatter uses JSON-style inline arrays):
```yaml
dependencies: ["SPEC-001", "SPEC-002"]
dependency_gate: implementation
```

A dependency must be DONE or REVIEW even when a stronger gate is selected.
validation and qualification additionally require current evidence for that dependency.
Changing the source or policy can invalidate evidence. A qualification gate cannot
advance solely because the previous spec is DONE.

A batch closes on reaching its successful-spec count or when the run ends.
If a dependent is waiting on validation and the current batch has not filled,
the runner may finish the run after closing the partial batch. Run the workflow
again to pick up newly eligible specs; it does not re-enter the selection loop
after final batch closure. Keep final partial validation enabled or validate
explicitly. For critical dependency chains consider batch size 1.
Qualification gates often require an operator-reviewed commit between runs.

## Choose a profile

The bundled nightly.toml is a default, not a cron schedule. Copy it to other filenames
in .ae-sdlc/workflows/ and adjust them. Keep nightly.toml for the install validator.
The following are complete illustrative profiles, not additional files installed by init.
All profiles use the same project verification.toml; profile settings schedule the same
configured check sets, not different suites.

### Fast: small, low-risk work

```toml
name = "fast"
max_specs = 3
continue_on_failure = true
parallelism = 1

[selection]
status = "READY"

[batch]
size = 3
validate_on_completion = true
validate_final_partial_batch = true

[qualification]
trigger = "manual"
required = false

[remediation]
mode = "report_only"
max_attempts = 0

[comments]
limit = 10
max_chars = 2000
max_total_chars = 6000
```

Save as .ae-sdlc/workflows/fast.toml. This reduces the amount of supplementary
comment context and leaves qualification explicit; it does not reduce required checks.
Use only when those shorter comment limits are appropriate. Accepted decisions belong in specs.

### Nightly: prepared epic

```toml
name = "nightly"
max_specs = 10
continue_on_failure = true
parallelism = 1

[selection]
status = "READY"

[batch]
size = 4
validate_on_completion = true
validate_final_partial_batch = true

[qualification]
trigger = "workflow_end"
required = false

[remediation]
mode = "report_only"
max_attempts = 0

[comments]
limit = 20
max_chars = 2000
max_total_chars = 12000
```

This matches the bundled default. Ten successful specs produce batches of 4, 4, 2
and three checkpoints (if no early stop or existing checkpoint recovery intervenes).
Validation runs per batch only if enabled in verification.toml.
Qualification is attempted at the end when enabled and prerequisites hold.

### Careful: high-risk or cross-module changes

```toml
name = "careful"
max_specs = 3
continue_on_failure = false
parallelism = 1

[selection]
status = "READY"

[batch]
size = 1
validate_on_completion = true
validate_final_partial_batch = true

[qualification]
trigger = "manual"
required = false

[remediation]
mode = "report_only"
max_attempts = 0

[comments]
limit = 20
max_chars = 2000
max_total_chars = 12000
```

Save as .ae-sdlc/workflows/careful.toml. Validation after each successful spec helps
localize regressions but costs more deterministic test time. It still requires enabled
validation and actual checks in the project policy. This is not a security sandbox.

## Verification checkpoints and release

The workflow config decides when to run stages; verification.toml defines the commands.
An enabled stage must contain checks. A disabled or unconfigured stage is not a pass.
Required check failure stops verification; the workflow reports unsuccessful evidence
without reversing the implementation status earned by completed specs.

Qualification triggers:
- manual: no scheduled qualification in the runner.
- batch_end: qualify each validated checkpoint when eligible.
- workflow_end: qualify the last checkpoint at the end of the run.

Qualification requires current passing validation AND a reachable Git HEAD whose tree
matches the working tree. In ordinary unattended development the agent leaves uncommitted
edits, so qualification can remain pending. With required = true a missing/unsuccessful
qualification when due fails the workflow. For a human-reviewed release path, prefer
manual and perform the following after checking and committing the exact validated tree:

```bash
ae-sdlc validate-work
# Review the source and commit it yourself, without changing the validated tree.
ae-sdlc qualify-work --checkpoint CHECKPOINT_ID
```

Replace CHECKPOINT_ID with the checkpoint reported by validation.
If source or policy changes, revalidate current source. A new commit of the same tree
can retain tree-scoped evidence. Do not confuse a disabled stage with successful evidence.

## Failures and recovery

Inspect the report and working tree before taking recovery action.
continue_on_failure only crosses unsuccessful execution when the runner can verify
that no working-tree changes remain; it is not permission to build on a partial patch.
An unsuccessful validation/qualification stops the run. A failed checkpoint on the
same tree is not automatically retried. Pending stage evidence may be resumed in a
later workflow; completed specs are not repeated.

| Situation | Action |
| --- | --- |
| Tracker update failed after implementation | ae-sdlc work recover; starts no coding agent |
| Spec BLOCKED, cause resolved | ae-sdlc work recover ID --requeue |
| Crash left spec IN_PROGRESS | Inspect and reconcile partial edits, then explicitly requeue |
| Current validation failed | Investigate logs, fix source or retry ae-sdlc validate-work --checkpoint ID as appropriate |
| Current qualification failed | Investigate and explicitly retry ae-sdlc qualify-work --checkpoint ID |
| Current source or policy differs from checkpoint | Validate current source and use its new checkpoint |
| Spec was edited while running | Review remote_edits in report against what was implemented |

Do not blindly reset the tree: it may contain accepted work from earlier specs.
Do not requeue unresolved requirements; update the canonical spec first.
The workflow never starts remediation sessions. Explicit validate-work --remediate
or qualify-work --checkpoint ID --remediate may launch a bounded agent fix session
when there is failed evidence and budget remains. Review the changes and evidence.
Requeue does not reset the remediation counters.

## Reports, telemetry and exit codes

The printed run_report path identifies .ae-sdlc-runtime/runs/<run>/report.json.
Inspect completed, blocked, failed, skipped, remote_edits, pending_updates,
checkpoints, verification_owed, verification_failed, error and any tree_blocked field.
Raw structured agent results are stored per spec when available.
A nonzero exit signals failure (including verification or pending tracker updates).
A zero exit is not proof every requested spec ran or every stage passed: inspect the
report for blocked/skipped specs, pending/disabled stages and remaining READY work.

Other generated data:
- checkpoints/<id>/: checkpoint, validation and qualification JSON and check logs.
- telemetry/: per-headless-adapter invocation, wall duration and available usage.
- remediation/: persistent fix-round accounting.
- pending/: tracker updates awaiting confirmation.

All paths are under .ae-sdlc-runtime/. Retain pending updates and checkpoint state
until reconciled. Runtime data should be Git-ignored; logs/results may contain private
project content. Usage measurements are described in [Context engineering](CONTEXT_ENGINEERING.md).

## Schedule externally

There is no daemon or built-in timer. Cron, a systemd timer or a CI runner can start
an already configured isolated job. Make the scheduler run from the intended checkout,
with the provider CLI and ae-sdlc on PATH, dedicated credentials, required project
services and a concrete scope ID. Record exit code and reports. Ensure only one runner
per project: the checkout lock cannot coordinate different machines or checkouts.
Do not automatically retry failures or commit/push unreviewed edits.
See [Security](SECURITY.md) for the isolation checklist and a container launch pattern.
