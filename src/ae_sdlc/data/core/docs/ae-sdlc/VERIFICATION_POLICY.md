# Verification policy

`.ae-sdlc/verification.toml` is the only file that may name commands for batch validation and release qualification. Specs describe the behavior and the evidence those stages must establish. They do not supply argv. Tracker comments and agent output are untrusted and never become commands.

The harness does not know pytest, Jest, Ragas, or any other product tool. A project lists its own checks. A missing file, a disabled stage, or a stage with no checks is not a pass.

## Stages

| Stage | What it establishes | Who runs it |
| --- | --- | --- |
| Implementation | The selected spec's own acceptance criteria | The `execute-work` session, within the limits below |
| Validation | Integration and regression of a checkpoint | `ae-sdlc validate-work`, or the workflow after specs |
| Qualification | Release or feature-enablement evidence for that same checkpoint | `ae-sdlc qualify-work` |

`[implementation]` has limits only. It has no `checks` array. Validation and qualification checks are the arrays below.

A checkpoint records the git HEAD, a digest of the working tree, and a digest of this file. Qualification runs only when validation evidence is current for that source and this policy. The stage record keeps the source it was produced for. Tree-scoped evidence still covers a later commit of the same tree, because the check result does not depend on commit identity; that commit does not rewrite the record. A different tree or a different policy is stale evidence, not a confirmed regression and not a pass. The harness does not interpret scores or metrics. A check passes only when its process exits 0 and the source is unchanged when the process returns.

## Limits

Omitted limits use these values. They are a ceiling, not a number of rounds the runner will start on its own.

| Key | Default | Meaning |
| --- | --- | --- |
| `implementation.max_remediation_rounds` | 3 | Fix cycles one spec may consume, including after `work recover --requeue` |
| `implementation.max_live_remediation_rounds` | 1 | Ceiling the session must apply to live or stochastic checks |
| `validation.max_specs_per_batch` | 4 | Successful specs per checkpoint during a workflow |
| `validation.max_remediation_rounds` | 2 | Explicit `validate-work --remediate` rounds for one checkpoint |
| `qualification.max_remediation_rounds` | 1 | Explicit `qualify-work --remediate` rounds for one checkpoint |

The workflow never starts a remediation session. `--remediate` does, and only when rounds remain. The count is kept under `.ae-sdlc-runtime/remediation/` and is not cleared by another workflow run or by requeue. When it is exhausted, the command refuses and starts nothing.

`require_scoped_verification` and `require_diff_review` tell the implementation session to keep its checks scoped to the spec and to review its own diff. They do not decide `COMPLETED`. The runner still compares claimed paths with the working tree.

## Implementation evidence

The spec decides which implementation checks are mandatory. `required_checks` lists their ids. `implementation_verification: not_required` is the explicit statement that this spec requires none. On Linear and Jira the same facts are description lines, `ae-sdlc-required-checks:` and `ae-sdlc-implementation-verification: not_required`. New specs should declare one explicitly. For compatibility, the current runtime treats an undeclared check list as not required; do not rely on omission when a behavior needs evidence. A nonempty required_checks list and not_required together conflict.

JSON Schema checks that a result has the right shape. It does not check that this spec's checks were reported. The runner does that when it accepts the result. `COMPLETED` stands when every required id is reported passed, and `verification.implementation` is `PASSED` when the result has that field. It also stands when the spec has no required checks (explicitly not required or undeclared) and the implementation state is `NOT_REQUIRED`, `PASSED`, or absent, with no failed, inconclusive, pending, or stale check. `PENDING`, `STALE`, `INCONCLUSIVE`, `FAILED`, and a missing required id do not.

Those check records are agent-reported. The runner does not watch the session's shell, and an `exit_code` on a check is not runner evidence. On a schema v2 result `evidence_source` is `agent`.

## Checks

Each check is a table:

```toml
[[validation.checks]]
id = "deterministic-tests"
argv = ["tool", "arg"]
timeout_seconds = 900
required = true
```

- `argv` is an array of strings. It is executed with `shell` left false. A string, an empty array, or a non-string element makes the policy invalid, and invalid policy does not run.
- `timeout_seconds` defaults to 900. A timeout is a failed check.
- `required` defaults to true. A required check must exit 0. Omitted does not mean optional.
- `schema_version` must be `1`.
- `enabled = true` with no checks is a configuration error, not a pass.
- `enabled = false`, or no policy file, means the stage is not run and is not passed.

Commands inherit the environment except tracker credentials (`LINEAR_*`, `ATLASSIAN_*`, `AE_SDLC_LINEAR_API_KEY`, `AE_SDLC_ATLASSIAN_*`), which are removed the same way as for an agent.

## Example

This is a project-specific illustration, not the policy installed by `ae-sdlc init`. The installed file leaves both stages disabled and lists no product commands.

```toml
schema_version = 1

[implementation]
require_scoped_verification = true
require_diff_review = true
max_remediation_rounds = 3
max_live_remediation_rounds = 1

[validation]
enabled = true
max_specs_per_batch = 4
max_remediation_rounds = 2

[qualification]
enabled = true
max_remediation_rounds = 1

[[validation.checks]]
id = "deterministic-tests"
argv = ["uv", "run", "pytest", "-n", "4"]
timeout_seconds = 900
required = true

[[qualification.checks]]
id = "eval-manifest"
argv = ["uv", "run", "python", "-m", "domivka.assistant.eval_manifest_cli", "verify"]
timeout_seconds = 120
required = true
```

A qualification command that reruns stale model-tier subjects belongs in the same array. Its arguments are part of that project's eval tooling, not of ae-sdlc.

## Commands

See [Workflow guide](WORKFLOW_GUIDE.md) for example execution profiles and [Configuration](CONFIGURATION.md) for the complete settings table.

```bash
ae-sdlc validate-work
ae-sdlc validate-work --checkpoint <ID>
ae-sdlc qualify-work --checkpoint <ID>
```

`ae-sdlc validate` remains the harness install check. It does not run this policy.

`ae-sdlc workflow` runs ready specs, then writes a checkpoint per batch. `[batch]`, `[qualification]` and `[remediation]` in the workflow file decide when validation and qualification run. `manual` never qualifies from the runner. `batch_end` qualifies every validated batch. `workflow_end` qualifies once, after the last checkpoint. `required = true` makes a missing or unsuccessful qualification a failed run, without closing the epic. `mode` must stay `report_only`. A stage that was run and did not pass makes the workflow exit 1. Specs stay at the status their implementation result earned. `DONE` means implementation is complete. It does not mean the checkpoint is release-qualified.

`continue_on_failure` continues only when the failed spec left the working tree unchanged. A failed validation or qualification stops the run. The next run resumes a pending stage for the same tree and does not repeat a finished spec. A failed stage on that same tree is reported and not rerun; `validate-work` and `qualify-work` are the explicit retry. Qualification runs its checks only when HEAD is a commit whose tree matches the working tree. Until then the checkpoint stays `QUALIFICATION_PENDING`.

Evidence is stored under `.ae-sdlc-runtime/checkpoints/<id>/`: `checkpoint.json`, `validation.json`, `qualification.json`, and `logs/<check-id>.log`. Each stage record keeps the git HEAD, the working-tree digest, the policy digest, and the identity it was produced for. Readiness is that record. A later commit of the same tree does not rewrite it. `checkpoint.json` keeps a derived `state`.
