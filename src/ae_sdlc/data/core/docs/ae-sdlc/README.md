# AE-SDLC (thin command-driven runtime)

Installed by `ae-sdlc init`. One shared set of durable artifacts, one skill set, one or more agent CLIs.

## Read in this order

| Guide | Use it for |
| --- | --- |
| [Quickstart](QUICKSTART.md) | Install, configure a backend, prepare and execute the first spec. |
| [Configuration](CONFIGURATION.md) | Supported keys, defaults, precedence, environment variables and limitations. |
| [Workflow guide](WORKFLOW_GUIDE.md) | Unattended preflight, fast/nightly/careful examples, checkpoints and recovery. |
| [Security](SECURITY.md) | Permission model, credential handling and isolation checklist. |
| [Verification policy](VERIFICATION_POLICY.md) | Check contracts, evidence, remediation and release qualification. |
| [Work backends](WORK_BACKENDS.md) | Local, Linear and Jira setup and status mapping. |
| [Context engineering](CONTEXT_ENGINEERING.md) | Readiness, bounded discovery, context and telemetry. |
| [Artifact store](ARTIFACT_STORE.md) | Spec and epic layout and lifecycle. |
| [Architecture](ARCHITECTURE.md) | Thin runtime design and internal responsibilities. |

## Skills

- `prepare-work` — turn a prompt or existing item into durable epic/spec artifacts.
- `execute-work` — implement a spec, several specs, or an epic with a minimal runtime path.
- `validate-work` — run the project validation checks for a checkpoint.
- `qualify-work` — run the project qualification checks for a validated checkpoint.
- `run-workflow` — run a named unattended workflow over READY specs, then its enabled verification stages.
- `work-status` — inspect durable work state.

How each agent invokes them is listed in `AGENTS.md` (`/name` for Claude Code, Cursor, opencode and Antigravity; `$name` for Codex).

## Shell entrypoint

```bash
ae-sdlc status [--ready|--blocked] [SCOPE]
ae-sdlc unblock SPEC-001
ae-sdlc prepare-work "<request>"
ae-sdlc execute-work SPEC-001
ae-sdlc workflow nightly EPIC-001
ae-sdlc validate-work [--checkpoint ID]
ae-sdlc qualify-work --checkpoint ID
ae-sdlc validate
```

Run these with the installed `ae-sdlc` command, from this repository or any directory inside it. Skills call that same command. `./ae-sdlc` in this repository is the file the installed command runs.

With several providers installed choose one via `--provider <name>` or `AE_SDLC_PROVIDER=<name>`.
The installed providers are listed in `.ae-sdlc/manifest.json`.

Work items are stored locally by default, or in Linear or Jira. See [WORK_BACKENDS.md](WORK_BACKENDS.md) for setup, status mapping, recovery and troubleshooting.

## Layout

```text
docs/product/            epics and executable specs
docs/project-memory/     cross-cutting project knowledge
.ae-sdlc/                artifact-store config, verification policy, result schemas, workflows, manifest
scripts/ae-sdlc/         work_store, runner, validator, providers/<name>.py adapters
```

If `ae-sdlc init` found a file that already existed with different content, the harness version was
written next to it as `<file>.ae_sdlc`. Merge those by hand, then delete the sidecars.
