# Thin Runtime Architecture

```text
User
 ├─ prepare-work   ──> durable epic/spec artifacts
 ├─ execute-work   ──> direct implementation
 ├─ validate-work  ──> deterministic checks for one checkpoint
 ├─ qualify-work   ──> release evidence for that same checkpoint
 └─ work-status    ──> deterministic local query

Scheduler
 └─ run-workflow
      ├─ one fresh headless agent execution per READY spec
      └─ one checkpoint per batch, then the stages the workflow file schedules
```

The implementation path is still one coding session per spec. Scoped implementation checks are part of that session. The primary session owns the spec and does not start batch validation, release qualification, or another top-level agent. Native scoped delegation under project/provider permissions is optional; it is not an AE-SDLC workflow stage. After each batch, the workflow writes a checkpoint. `.ae-sdlc/workflows/<name>.toml` decides whether that checkpoint is validated immediately and whether qualification runs at each batch, only at the end, or only when someone runs `qualify-work`. The commands themselves stay in `.ae-sdlc/verification.toml`. Those checks are a deterministic step, not a second agent. The workflow does not remediate them. A later run resumes a pending stage instead of repeating a finished spec. A failed checkpoint on the same tree stops the next run. `validate-work --remediate` and `qualify-work --remediate` are the explicit, bounded path. See [VERIFICATION_POLICY.md](VERIFICATION_POLICY.md).

## Why

The harness should improve specification, persistence, and unattended scheduling without multiplying token cost through repeated model/tool loops.

Product decomposition and implementation execution are separate concerns. A spec is the default executable unit. Prepare a standalone spec for one coherent change; use an epic for genuinely separable work (the preparation skill asks for at least two specs for a new epic). Existing local artifacts may still contain a single-spec epic.

## Runtime budget principle

Harness-specific tool calls inside `execute-work` should normally be one `ae-sdlc work start` and one `ae-sdlc work finish` per spec.

The model may use ordinary repository read/search/edit commands and optional bounded native delegation, but it should not call any other harness script.

See [CONTEXT_ENGINEERING.md](CONTEXT_ENGINEERING.md) for readiness, conditional skill activation, skeletons and context handoff.

For operator-facing configuration and startup steps, see [Configuration](CONFIGURATION.md) and [Workflow guide](WORKFLOW_GUIDE.md).

## Unattended runs

Run one workflow runner per project. `ae-sdlc workflow` holds a lock under `.ae-sdlc-runtime/` that stops a second runner on the same checkout. Nothing stops a runner on another machine: Jira and Linear status changes are not atomic compare-and-swap operations, so the runner re-reads status and revision before it starts a spec but cannot guarantee exclusive ownership.

| Run outcome | Status | In the run report |
| --- | --- | --- |
| `COMPLETED`, agent exit 0 | `DONE`, or `REVIEW` on Linear or Jira with `status_review` | `completed` |
| `BLOCKED`, `NEEDS_INPUT` | `BLOCKED`, reason from the agent | `blocked` |
| `FAILED`, `PARTIAL`, agent crash, no result | `BLOCKED`, reason starts with `Execution failed:` | `failed` |

A `COMPLETED` result whose implementation evidence is failed, inconclusive, pending, stale, or missing a check the spec requires is recorded as `FAILED` before that table applies. A spec with no required checks is accepted without implementation evidence, including legacy specs with no declaration. Prefer an explicit `implementation_verification: not_required` for new specs that need no checks. A conflicting declaration or failed/pending/stale/inconclusive evidence is not accepted. The report keeps the check list. The checks are the agent's report, not a trace of its shell. `pending_stages` records batch validation or release qualification still owed. A failed stage, or missing/unsuccessful qualification when scheduled as required, makes the workflow exit 1 without changing the spec status that the implementation result earned. Optional qualification can remain pending. A disabled stage is not a pass. When a completed spec still lists it, the report includes `verification_owed`. `DONE` means the implementation is complete. It does not mean the checkpoint is release-qualified.

The remediation count for a spec or a checkpoint lives under `.ae-sdlc-runtime/remediation/`. Another workflow run does not clear it, and neither does `work recover --requeue`.

The runner never repeats a spec by itself. A stopped spec, including one left `IN_PROGRESS` by a crash, runs again only after `ae-sdlc work recover <ID> --requeue`.

Before it updates the tracker, the runner saves the update under `.ae-sdlc-runtime/pending/`, and removes it once the provider confirms. If the update fails, the code is already written: `ae-sdlc work recover [ID]` retries only the update and starts no agent.

The runner gives the agent the newest comments, limited by `[comments]` in the workflow file, as untrusted data. The agent returns findings in its result, and the runner posts them only to the spec or items linked to it, using a stable key that prevents duplicates. An epic becomes `DONE` only when it has specs, all of them are `DONE`, and any `exit_requirements` it declares are met by a current checkpoint. `DONE` on a spec means the implementation is complete. It does not mean the checkpoint is release-qualified. A spec may set `dependency_gate` to `validation` or `qualification` when `DONE` or `REVIEW` on a dependency is not enough.

The runner compares a spec's revision before and after its agent runs and lists a difference under `remote_edits` in the report. The outcome still applies, because the code is already written.
