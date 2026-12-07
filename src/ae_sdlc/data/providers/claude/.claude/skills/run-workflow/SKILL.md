---
name: run-workflow
description: Run a named unattended workflow over READY specs. Use the deterministic shell runner instead of manually reproducing scheduling logic in the model session.
disable-model-invocation: true
argument-hint: "<workflow-name> <EPIC-or-SPEC>"
allowed-tools: Bash(ae-sdlc workflow:*)
---

# Run Workflow

For unattended/batch execution, invoke the repository runner once:

```bash
ae-sdlc workflow <workflow-name> <scope>
```

Example:

```bash
ae-sdlc workflow nightly EPIC-001
```

The runner owns scheduling and status transitions. It loads artifact metadata in-process and starts one fresh headless Claude Code execution per eligible spec.

Do not manually loop over specs in the current model session when the user explicitly requested the background workflow.

The workflow file decides when a batch is validated and when qualification runs (`manual`, `batch_end`, or `workflow_end`). The runner records a checkpoint after each batch and runs only the checks named in `.ae-sdlc/verification.toml`. It does not start a remediation session. A later run resumes a pending checkpoint stage instead of repeating a finished spec. `continue_on_failure` does not continue after a failed spec that changed the working tree.

The runner warns when no sandbox is declared. Project owners may opt into the old refusal policy
with AE_SDLC_REQUIRE_SANDBOX=1; AE_SDLC_SANDBOX=1 declares existing isolation, not a sandbox
created by AE-SDLC. Respect project policy; never invent an isolation declaration. If the project
requires isolation and the runner refuses, report that to the user.
