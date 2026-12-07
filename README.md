# ae-sdlc

[![CI](https://github.com/Andrzej22/ae-sdlc-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/Andrzej22/ae-sdlc-cli/actions/workflows/ci.yml)

A small Python CLI that installs a spec-driven workflow for coding agents into an existing repository.

It separates two steps that agents usually blur together:

1. **Prepare**: an agent turns a request into an epic and one or more specs. Each spec has numbered
   requirements, acceptance criteria, dependencies and a status. It writes no application code.
2. **Execute**: an agent (the same one or a different one) implements one `READY` spec, then reports a
   structured result that sets the spec to `DONE` or `BLOCKED`.

Specs are stored outside the agent's session: as Markdown in the repository, or as Linear or Jira issues.
A later session, a different agent, or an unattended nightly run can pick up where the last one stopped.

Supported agent CLIs: **Claude Code, Codex, Cursor, opencode, Antigravity**.

Status: early (`0.2.0`), single maintainer, not published to PyPI.

## What it is not

- It does not provide a model or run agents itself. It calls the agent CLIs you already have installed
  and are logged into.
- It is not an orchestration framework. Each spec runs in one fresh agent process. There is no harness-managed
  multi-agent loop, review phase or automatic retry. Native provider delegation is optional.
- It does not merge or open pull requests. The code ends up in your working tree.

## Thin by design

An earlier version of this harness wrapped every implementation in quality machinery. The default path
now deliberately leaves it out, to keep runtime and token overhead low:

- automatic verifier, reviewer and researcher subagents;
- quality profiles and automatic quality escalation;
- quality-gate scripts and quality CI;
- post-implementation verification and review loops, and a separate security-review phase;
- persistent `plan.md`, `verification.md` and `review.md` artifacts;
- per-step artifact-store calls and hook scripts that run on every shell or tool action;
- stories and tasks as mandatory decomposition layers: a spec is the executable unit;
- helper-script calls from the model while it implements.

What each step is for:

```text
prepare-work = reasoning-heavy product and spec work
execute-work = thin implementation path, close to a bare agent session
run-workflow = deterministic scheduler, one fresh headless agent run per ready spec
work-status  = deterministic query, no model
```

`execute-work` implements the selected spec and runs the scoped implementation checks that spec requires.
The check set is bounded by behavior, risk, time, and the remediation budget. A full suite runs only when
the spec or the project verification policy requires it. Each spec gets its own result and evidence, even
when related specs share an interactive session. `COMPLETED` means every check id the spec lists in
`required_checks` was reported passed, or no checks are required (including legacy specs with no declaration).
New specs should explicitly declare required checks or `implementation_verification: not_required`.
A pending, stale, inconclusive, or missing required check is not complete. Batch validation and
release qualification stay pending and are not started here.
For many independent specs, use `run-workflow`, so that each gets a fresh, bounded context.

## Documentation

Start with the [Quickstart](src/ae_sdlc/data/core/docs/ae-sdlc/QUICKSTART.md), then use the
[Configuration reference](src/ae_sdlc/data/core/docs/ae-sdlc/CONFIGURATION.md) to configure the
project and the [Workflow guide](src/ae_sdlc/data/core/docs/ae-sdlc/WORKFLOW_GUIDE.md) for unattended
execution, example profiles and recovery. Read [Security](src/ae_sdlc/data/core/docs/ae-sdlc/SECURITY.md)
before running agents unattended. See the [documentation index](src/ae_sdlc/data/core/docs/ae-sdlc/README.md)
for all guides; they are installed under `docs/ae-sdlc/` in your project.

## Install

Requires Python 3.11+ and at least one of the agent CLIs on `PATH`.

```bash
git clone <this repo> && cd ae-sdlc
pipx install .                 # or: uv tool install .

cd <your project>
ae-sdlc init --providers claude,codex   # or --providers all; without flags, choose interactively
ae-sdlc validate
```

`ae-sdlc` finds the initialized repository from the current directory upward. `pipx` and `uv tool` put the command on `PATH`, usually in `~/.local/bin`. Open a new terminal after installing so the shell picks that up.

Start the coding agent from that terminal. Skills and permission rules call `ae-sdlc`, and the agent inherits `PATH` from the shell that launched it. A desktop launcher, or Codex's project sandbox, does not see `~/.local/bin`, so the command is missing there. The repository file `./ae-sdlc` is what the installed command runs; agents do not call it.

`init` never overwrites an existing file. If a file such as `AGENTS.md`, `CLAUDE.md`, `.gitignore` or
`opencode.json` already exists with different content, the harness version is written next to it as
`<file>.ae_sdlc` and listed at the end so you can merge it by hand. Running `init` again is safe.

## Usage

Inside the agent, as skills or slash commands (`/name` in Claude Code, Cursor, opencode and Antigravity;
`$name` in Codex):

| Skill | Does |
| --- | --- |
| `prepare-work` | Turns a request into an epic and specs. Asks blocking questions instead of guessing. |
| `execute-work` | Implements one or more `READY` specs. |
| `validate-work` | Runs configured validation checks for a checkpoint or current workspace. |
| `qualify-work` | Runs configured release qualification checks for a validated checkpoint. |
| `work-status` | Shows work items, their status and dependencies. |
| `run-workflow` | Runs a named unattended workflow over `READY` specs. |

The same steps from the shell, headless:

```bash
ae-sdlc --provider claude prepare-work "Add CSV export to the reports page"
ae-sdlc --provider codex  execute-work SPEC-001        # a different agent can implement it
ae-sdlc status --ready
ae-sdlc --provider codex  workflow nightly EPIC-001 --max-specs 5
```

When several providers are installed, select one per command with `--provider` or `AE_SDLC_PROVIDER`.
`--model` is passed through to the agent CLI.

### Work lifecycle

```text
DRAFT ──(no blocking questions)──> READY ──> IN_PROGRESS ──> DONE
                                                   │  └─(with status_review)─> REVIEW ──(a person)──> DONE
                                                   └───────> BLOCKED ──(work recover --requeue)──> READY
```

- `DONE` means implemented in the working tree, not merged. On Linear or Jira with `status_review` set (for example
  to "In Review"), finished work waits in `REVIEW` until a person marks it `DONE`; everywhere else it goes
  straight to `DONE`. Opening the branch or PR is left to a person.
- By default a spec runs only when it is `READY` and all its dependencies are `DONE` or in `REVIEW`.
  Stronger `dependency_gate` settings additionally require current validation or qualification evidence.
  An epic is `DONE` only when it has specs, all are `DONE`, and its declared `exit_requirements` are met.
- `workflow` starts one fresh agent per eligible spec, in dependency order, and writes a report to
  `.ae-sdlc-runtime/runs/<run>/report.json`.
- Nothing is retried automatically. A failed or crashed spec ends `BLOCKED` until you requeue it.
- If the tracker update fails after the code is written, it is saved locally and
  `ae-sdlc work recover` finishes it without starting an agent.

### Where work items live

```bash
ae-sdlc backend connect linear    # or: jira. Stores the key in the project's git-ignored .env as AE_SDLC_LINEAR_API_KEY, discovers team/project and statuses
ae-sdlc backend doctor            # checks the active backend with real read-only calls
ae-sdlc backend use local         # back to Markdown in docs/product/
```

| | local (default) | Linear | Jira |
| --- | --- | --- | --- |
| Epic | `docs/product/epics/EPIC-*.md` | Project, or a labelled issue in a pinned project | Epic |
| Spec | Markdown with frontmatter | Issue / sub-issue | Task or configured type |
| Dependency | `dependencies:` frontmatter | blocked-by relation | `Blocks` link |
| Comments | no | yes | yes |

Linear and Jira are accessed through their hosted MCP servers. Tracker credentials are never passed
to the coding agent's environment. Details, status mapping, recovery and troubleshooting:
[`WORK_BACKENDS.md`](src/ae_sdlc/data/core/docs/ae-sdlc/WORK_BACKENDS.md), installed as
`docs/ae-sdlc/WORK_BACKENDS.md`.

## What gets installed into your project

```text
ae-sdlc                     shell entrypoint (Python script, no package needed for the local backend)
AGENTS.md / CLAUDE.md ...   agent instructions
.claude/ .codex/ .cursor/ .opencode/ .agents/   per-agent skills and permission config
.ae-sdlc/                   result JSON schemas, workflow definitions, manifest
scripts/ae-sdlc/            work store, runner, validator, one adapter per agent CLI
docs/product/               epic and spec templates (and specs, on the local backend)
docs/project-memory/        constraints, glossary, decisions, lessons shared across sessions
```

`prepare-work` resolves material ambiguity and records a compact Implementation Context. It selects
`pragmatic-architect` for material design decisions and `ai-engineering-mentor` for AI design.
New or changed structural contracts can use a skeleton-first implementation within the same session.
See [Context Engineering](src/ae_sdlc/data/core/docs/ae-sdlc/CONTEXT_ENGINEERING.md) for readiness,
Golden References, optional native delegation, context limits, telemetry and the upgrade procedure.

## Security model

The defaults are deliberately permissive. Restrictions are not built in yet. Tighten them for your
environment before you run agents unattended.

**What an agent can do.** Every adapter starts the agent CLI so that it works without approval prompts.
The agent runs as your user. It can run shell commands and read every file you can read.

| Agent CLI | Execution mode in the adapter | Where to tighten it |
| --- | --- | --- |
| Claude Code | `--permission-mode acceptEdits --allowedTools Bash` (any shell command) | `providers/claude.py`, `.claude/settings.json` |
| Codex | `project-edit` profile: workspace writes, network on | `.codex/config.toml`, `.codex/rules/` |
| Cursor | `--force --trust --sandbox disabled` | `providers/cursor.py`, `.cursor/cli.json` |
| opencode | `--auto`; any bash command except a short denylist | `providers/opencode.py`, `opencode.json` |
| Antigravity | `--dangerously-skip-permissions` | `providers/agy.py` |

Adapters live in `scripts/ae-sdlc/providers/` in your project. Each one marks the permissive part
with a `SECURITY:` comment.

**What the existing measures do and do not do.**

- The tracker credentials file uses mode `600`, and a new project `.env` is created with it. This stops other users from reading it. It does not
  stop an agent running as the same user.
- `LINEAR_*`, `ATLASSIAN_*` and the project-scoped `AE_SDLC_LINEAR_API_KEY` / `AE_SDLC_ATLASSIAN_*` are removed from the agent's environment, and the prompt tells the
  agent not to call the tracker. This keeps secrets out of the environment. The file on disk is still
  readable.
- Deny rules for `.env` and `credentials.json` match file names only. They are not an isolation boundary.

**Untrusted input.** Spec text and tracker comments become part of the agent's prompt. On Linear or
Jira, anyone who can edit an issue can inject instructions, and the agent may follow them with shell
access (prompt injection, OWASP LLM01 and LLM06). Comments are labeled as untrusted data, but a label
does not enforce anything.

**The unattended gate.** `ae-sdlc workflow` refuses to start unless one of these holds:

- `AE_SDLC_SANDBOX=1` is set. This is the operator's statement that the process runs in a container
  or VM that sees only this checkout and the network it needs. It is not verified.
- `--allow-unsandboxed` is passed for this run. The run report records `"sandbox": "unsandboxed"`.

Headless `prepare-work` and `execute-work` from the shell are started by you, one at a time, and are
not gated. They use the same permissive adapter flags.

**A reasonable sandbox for nightly runs:** a container running as a non-root user, with only the
checkout mounted (not `$HOME`). Give it a dedicated, narrowly scoped tracker token and allow outbound
traffic only to the model API and the tracker. Use a separate clone or worktree, so a bad run can be
thrown away.

## Technology

- Python 3.11+, standard library for the installed runtime; `hatchling` build
- [`mcp`](https://pypi.org/project/mcp/) Python SDK (streamable HTTP) and `httpx2` for Linear and Jira
- Agent CLIs driven as subprocesses in headless mode. Claude Code, Codex and Antigravity enforce the
  result JSON schema in the CLI. Cursor and opencode get the schema in the prompt only
- The runner does not trust the agent's report. It validates every result against the schema itself,
  for every provider (`work/result.py`, standard library only). It also compares `changed_files` with
  what really changed in the git working tree during the run (`work/worktree.py`). A spec becomes
  `DONE` (or `REVIEW`) only on exit code 0, a valid `COMPLETED` result, the spec's required implementation
  checks reported passed (or no required checks), and, when the Git comparison is available, a changed
  working tree with no claimed non-ignored file left unchanged. An unavailable comparison is reported
  as unchecked. Failed acceptance ends `BLOCKED`. The runner compares those check ids with the
  agent's report; it does not re-run the commands. Changes the agent did not list are recorded in the
  run report under `verification`, but do not fail the run
- `pytest`, with a fake MCP server for backend tests; `uv` / `pipx` for install

## Development

```bash
uv sync                              # installs the package plus the dev group (pytest, ruff)
uv run pytest                        # live Linear/Jira tests are opt-in, see tests/test_e2e_live.py
uv run ruff check .
```

CI (`.github/workflows/ci.yml`) runs ruff, the test suite on Python 3.11-3.13 (Linux) and 3.13 (macOS),
and an install smoke test: `ae-sdlc init --providers all` in a fresh repository, `ae-sdlc validate`,
and a check that an unattended run refuses to start without a sandbox. Live tracker tests do not run in CI.

Layout: `src/ae_sdlc/` is the installer and the remote-backend code. `src/ae_sdlc/data/core` holds the
shared runtime, docs and schemas copied into projects. `src/ae_sdlc/data/providers/<name>` holds
per-agent skills, config and adapters. Design notes and the backend plan are in `docs/`.

## Known limitations

- One workflow runner per checkout (enforced by a lock). Linear and Jira have no conditional writes, so
  runners on different machines can race.
- Agents run with permissive execution modes and can read the credentials file (mode `600` does not
  stop the same user). See [Security model](#security-model).
- Jira needs a scoped API token or service-account key. OAuth is not automated.
- Edits made to a spec while its agent runs are reported, not merged.
- `changed_files` is checked only in a git working tree. Elsewhere the report says `"checked": false`.
  The check confirms that files changed, not that the change is correct. It does not re-run the
  agent's tests (`command_run`).
- Validation of results applies to unattended runs. `ae-sdlc work finish`, used by interactive
  sessions, keeps its lighter check.
- The runner lock uses `fcntl`, so it runs on Linux, macOS and WSL only. Native Windows is not supported.
