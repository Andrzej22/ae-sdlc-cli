# Quickstart

This guide takes a new or existing project from installation to its first implemented spec.
For every supported setting see [Configuration](CONFIGURATION.md); for unattended operation
see [Workflow guide](WORKFLOW_GUIDE.md).

## 1. Install and initialize

Use Python 3.11+, Git, and at least one supported agent CLI installed and authenticated
in the environment where you intend to run it. Workflow locking requires Linux, macOS or WSL.
The CLI does not supply a model subscription or credentials.

From a clone of the AE-SDLC repository:

```bash
uv tool install .
# Alternatively: pipx install .
cd /path/to/your/project
ae-sdlc init --providers claude,codex
ae-sdlc validate
```

Use the provider(s) actually installed on your machine. Ensure the installed ae-sdlc
command and provider executable are on PATH in the shell that starts the agent.
Review and merge any reported *.ae_sdlc sidecars instead of overwriting custom files.
For upgrades, reinstall the package from the desired revision, repeat init with existing
providers, review/merge sidecars and run validate again. Product code and existing specs
are not automatically migrated.

## 2. Choose where work lives

The default local backend needs no tracker or API key. For a new project, start there.
For a shared team backlog, connect one remote backend:

```bash
ae-sdlc backend connect linear
# Alternatively: ae-sdlc backend connect jira
ae-sdlc backend show
ae-sdlc backend doctor
```

The connect command prompts for credentials and team/project/status settings.
Do not put secrets in work.toml. Switching backend does not move existing work.
See [Work backends](WORK_BACKENDS.md).

## 3. Describe product checks

Start with the installed .ae-sdlc/verification.toml. The implementation section
sets limits for scoped checks. Batch validation and release qualification are disabled
until you supply actual project commands. Do not enable an empty stage.

Identify the existing commands for a focused unit test, cross-component regression
suite, and (if relevant) release checks. Run them yourself before wiring them into
the policy. See [Verification policy](VERIFICATION_POLICY.md) and the illustrative
configuration in [Configuration](CONFIGURATION.md). Do not point unattended checks
at a production environment.

## 4. Prepare a small real task

From the project shell, for example:

```bash
ae-sdlc --provider claude prepare-work "Add CSV export to the reports page"
ae-sdlc status --ready
```

Or invoke /prepare-work inside Claude Code (use $prepare-work in Codex). Answer
blocking questions before implementation. The agent publishes the spec and reports
its actual ID; it must not write application code in preparation. For one coherent
change use a standalone spec; split into an epic only for genuinely separate units.

Inspect the resulting spec. Confirm the outcome, scope, constraints, relevant
entrypoints/Golden References, acceptance criteria and required evidence. Do not
mark unresolved material decisions READY. See [Context engineering](CONTEXT_ENGINEERING.md).

## 5. Execute and inspect

Substitute the ID returned by preparation for SPEC-001 below (remote IDs differ):

```bash
ae-sdlc work get SPEC-001
ae-sdlc --provider claude execute-work SPEC-001
ae-sdlc status SPEC-001
git diff --stat
git diff
```

The agent implements the spec, runs its scoped checks and reports its result.
DONE means implemented, not merged or released. A remote backend configured with
a review status uses REVIEW instead. Inspect the code and independently verify
the acceptance criteria before committing or opening a PR yourself.
If BLOCKED, investigate the cause before using work recover ID --requeue.

## 6. Try unattended execution

Only after the interactive path works, use an isolated checkout and configure
the real validation commands. In an existing, properly isolated sandbox:

```bash
AE_SDLC_SANDBOX=1 ae-sdlc --provider claude workflow nightly SPEC-002 --max-specs 1
```

Use an actual READY spec (or an epic ID) instead of SPEC-002. The environment
variable declares isolation; it does not create it. Without a declaration the runner
warns and continues by default. Set AE_SDLC_REQUIRE_SANDBOX=1 to opt into refusal.
See [Security](SECURITY.md).
Review the printed run_report path, checkpoint evidence and Git diff.
The runner does not schedule itself, push or open PRs. It commits only if you enable
[one commit per spec](WORKFLOW_GUIDE.md#commit-each-accepted-spec).

## Next steps

- [Configuration reference](CONFIGURATION.md) for provider selection, workflow keys and defaults.
- [Workflow guide](WORKFLOW_GUIDE.md) for batches, dependency gates, qualification and recovery.
- [Security](SECURITY.md) before running agents without supervision.
