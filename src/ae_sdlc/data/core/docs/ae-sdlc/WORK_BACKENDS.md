# Work backends

Epics and specs live in one active backend: `local` (Markdown under `docs/product/`, the default), `linear` or `jira`. Code is always written to this repository; only the work items move.

| Canonical concept | local | Linear | Linear with `project` set | Jira |
| --- | --- | --- | --- | --- |
| Where work lives | `docs/product/` | the team | one project of the team | the project |
| Epic | `docs/product/epics/EPIC-*.md` | a new Project | Issue labelled `ae-sdlc-epic` | Epic |
| Spec | Markdown file | Issue in the epic's Project, or a standalone Issue | sub-issue of its epic, or a standalone Issue | Task, or the configured work type |
| Dependency | `dependencies:` frontmatter | blocked-by relation | blocked-by relation | `Blocks` link |
| Comments | not supported | yes | yes | yes |

## Selecting a backend

```bash
ae-sdlc backend connect linear   # or: jira. Stores credentials and discovers settings
ae-sdlc backend doctor           # verifies the active backend with real read-only calls
ae-sdlc backend use linear       # refuses a backend that fails its checks
ae-sdlc backend show
```

Remote backends need the installed `ae-sdlc` package (`pipx install`, `uv tool install`); `local` needs neither the package nor credentials. The selection and non-secret settings are in `.ae-sdlc/work.toml`. With no file, the backend is `local`.

```toml
[work]
backend = "linear"

[linear]
team = "Andrzej22"
project = "ae-sdlc-test"   # optional; see below
```

An epic is for two or more independent specs. A single spec is a standalone item: in Linear a Project holding one issue is noise.

### Linear: one project for all work

Without `project`, every epic becomes a new Linear Project. With `project` set under `[linear]`, all work goes into that one project, as with a Jira project: an epic is an Issue labelled `ae-sdlc-epic` and its specs are sub-issues. The project can be created by hand in Linear; `backend connect linear` lists the team's projects to choose from, or set the project's name, `P-…` identifier or slug yourself. ae-sdlc never changes the project's own status, and `status`, `work list` and `workflow` take the epic's issue key (`AND-7`), not the project. Changing `project` later does not move existing work.

The plan's suggested `[work.context]` and `[work.execution]` tables are not read; comment limits are `[comments]` in the workflow file. Such tables are kept when `work.toml` is rewritten.

### Local fallback and switching

`ae-sdlc backend use local` returns to the Markdown workflow at any time. Switching only changes which backend new commands use: nothing is copied, deleted or synchronized, and each backend keeps its own work. A tracker update still owed to the previous backend stays saved; switch back and run `ae-sdlc work recover` to finish it.

## Credentials and permissions

The first match is used, per provider:

1. Project-scoped, with the `AE_SDLC_` prefix: `AE_SDLC_LINEAR_API_KEY`; `AE_SDLC_ATLASSIAN_SERVICE_ACCOUNT_KEY`, or `AE_SDLC_ATLASSIAN_EMAIL` with `AE_SDLC_ATLASSIAN_API_TOKEN`. Read from the process environment, then from `.env` in the project root. The file is only read, never executed, and its mode is not checked (unlike `credentials.toml`), because other tools share it.
2. Environment: `LINEAR_API_KEY`; `ATLASSIAN_SERVICE_ACCOUNT_KEY`, or `ATLASSIAN_EMAIL` with `ATLASSIAN_API_TOKEN`.
3. `~/.config/ae-sdlc/credentials.toml` (respects `XDG_CONFIG_HOME`; `AE_SDLC_CREDENTIALS_FILE` overrides the path), which must have mode `600`.

The prefixed names come first so that a key bound to one project is never overridden by an ambient `LINEAR_API_KEY` that belongs to another workspace, which fails as `unknown work item` because the issue is not visible to that key.

`backend connect` writes the key to the project's `.env` through a hidden prompt (replacing only the `AE_SDLC_*` lines and keeping the rest and the file's mode; a new file gets `600`) and adds `.env` to `.gitignore` when git does not already ignore it. Never put a token in `work.toml` or on a command line. The bundled provider settings no longer deny access to .env by default; owners can add their own native restrictions (see [Security](SECURITY.md)).

Coding agents never inherit `LINEAR_*` or `ATLASSIAN_*`. For interactive `prepare-work` and `execute-work`, whose agent runs `ae-sdlc work` itself, credentials found in the environment are moved to a temporary mode-600 file for the length of the run; `AE_SDLC_CREDENTIALS_FILE` gives the agent its path, not the secret, and the file is deleted afterwards. Credentials from `.env` or `credentials.toml` are used as they are.

**Linear** needs an API key whose user can read the team and create issues, projects, labels and comments.

**Jira** needs a *scoped* Atlassian API token or service-account key with read and write access to Jira, on a project where the user can create issues and links, transition issues and comment. An organization admin must allow API-token access to the Atlassian MCP server. Otherwise `doctor` reports a permission failure and only OAuth is possible, which this release does not automate.

## Workflow status mapping

| Canonical | Linear (by state type) | Jira (saved in `[jira]` by `backend connect`) |
| --- | --- | --- |
| `DRAFT` | backlog or triage | `status_draft` |
| `READY` | unstarted | `status_ready`; plus the label `ae-sdlc-ready` when it shares a status with `DRAFT` |
| `IN_PROGRESS` | started, preferring one named In Progress over review or blocked states | `status_in_progress` |
| `REVIEW` | the started state named by `status_review`; not available without it | `status_review`; not available without it |
| `BLOCKED` | a native Blocked state, or a label (see below) | `status_blocked`, or a label (see below) |
| `DONE` | completed | `status_done` |

**Blocking and unblocking in the tracker.** With a native Blocked status, move the issue out of it: to the `READY` status to run the spec again. Without one, ae-sdlc uses two labels:

- `ae-sdlc-blocked-in-progress` is set when a run stops. The issue stays in progress, and is blocked only while it is there. Move it to the `READY` status (for example Todo) and the spec is `READY`; the leftover label has no effect and is removed when the spec starts.
- `ae-sdlc-blocked` blocks in any open status until it is removed. Add it by hand to hold a spec back.

On Jira, when `DRAFT` and `READY` share a status, a stopped spec keeps the label `ae-sdlc-ready`, so moving it back makes it `READY`. Specs blocked by an earlier version lack these labels: use `work recover ID --requeue` once.

**Review step (Linear and Jira, optional).** Without `status_review`, a finished spec goes straight to `DONE`, and `DONE` means implemented in the working tree, not merged. With `status_review = "In Review"` under `[linear]` or `[jira]` (`backend connect` offers it when the team or project has such a state), a finished spec goes to `REVIEW` and waits there until a person marks it Done in the tracker. On Linear `status_review` must name a `started` state other than the In Progress one; on Jira it must name a status no other canonical status uses, and the project's spec type must offer a move to it (`backend doctor` checks that the status exists for the spec type; the epic type is not checked, because an epic never goes to review). A spec in `REVIEW` satisfies its dependents for implementation. A spec can require more by setting `dependency_gate` to `validation` or `qualification`: the dependency must also have that evidence on the current tree. Only `DONE` specs complete an epic, and an epic with `exit_requirements` stays open until a current checkpoint meets them. `DONE` does not mean release-qualified. Opening the branch or pull request is left to a person. The local backend has no review step. Without `status_review` on Jira, a person moving an issue to the workflow's own review status leaves it outside the mapping: it is shown as it is, never runs and never satisfies a dependency.

When the runner starts a spec, Linear also assigns it to the owner of the API key, if the server accepts an `assignee` argument.

In Linear, `status_<canonical>` in `[linear]` pins a state by name. A canceled Linear issue never runs and never satisfies a dependency. A Jira status outside the mapping (including a review status that `status_review` does not name) is shown as it is, never runs and never satisfies a dependency. Provider workflows are never modified.

## Comments

Before a spec starts, its newest comments are given to the agent as untrusted data; `[comments]` in the workflow file sets `limit`, `max_chars` and `max_total_chars` (defaults: 20, 2000 and 12000 respectively). These are recent-comment and character caps, not a model token budget; the spec stays complete. Interactive `work context ID --full-context --comments 40` can expand the selected comments without changing status. See [Context engineering](CONTEXT_ENGINEERING.md). In a headless run the agent gets no tracker credentials in its environment and is told not to call the tracker (it may still read the credentials file if exposed inside its environment; see [Security](SECURITY.md)): it returns findings in its result, and the runner posts them only to the spec, its epic or items linked to it, at most 5 per run, with a stable key that prevents duplicates. Dropped findings are listed in the run report. A completed spec receives one summary comment.

## Headless usage

Follow the [Workflow guide](WORKFLOW_GUIDE.md) and [Security](SECURITY.md) before unattended execution.

```bash
export LINEAR_API_KEY=...
ae-sdlc --provider claude workflow nightly ENG-PROJECT --max-specs 5
```

A `workflow` run starts one fresh agent per eligible spec, in dependency order, and writes `.ae-sdlc-runtime/runs/<run>/report.json`. It exits non-zero if a spec failed, the tracker failed, or an update is still owed. `LINEAR_*` and `ATLASSIAN_*` are removed from the agent's environment. A lock allows one runner per checkout. The runner warns when no sandbox is declared. Set `AE_SDLC_REQUIRE_SANDBOX=1` to opt into refusal, with `AE_SDLC_SANDBOX=1` declaring existing isolation and `--allow-unsandboxed` explicitly overriding that opt-in policy for a workflow run.

## Recovery

| Situation | Command | Effect |
| --- | --- | --- |
| The run finished but the tracker update failed (`pending_updates` in the report) | `ae-sdlc work recover [ID]` | Finishes the status and comments. Starts no agent |
| A spec ended `BLOCKED` and the cause is resolved | `ae-sdlc unblock ID`, or move the issue to the `READY` status in the tracker | Back to `READY`, so that the next run picks it up |
| A crash left a spec `IN_PROGRESS` | `ae-sdlc work recover ID --requeue` | Back to `READY`. Check the working tree first |
| `prepare-work` failed part-way | Publish the same document again | Existing work is reused, not duplicated |

Nothing repeats a spec automatically. A failed run has a blocker that starts with `Execution failed:`, and a product question has the agent's own reason.

If `remote_edits` in the report lists a spec, someone changed it while its agent ran. Its outcome still applies; compare the current spec with what was implemented.

## Troubleshooting

| Exit code | Meaning | First step |
| --- | --- | --- |
| 2 | invalid input | fix the JSON payload or arguments |
| 3 | not found | check the id and the active backend (`backend show`) |
| 4 | revision conflict | read the item again, then retry |
| 5 | invalid transition | `ae-sdlc work get ID`; the message names the status or dependency |
| 6 | configuration or missing capability | `ae-sdlc backend doctor` |
| 7 | authentication or permission | check the token, its scopes and `chmod 600` on the credentials file |
| 8 | rate limit, timeout or outage | retry later; for a finished run use `work recover` |

```bash
ae-sdlc backend show                 # active backend and settings
ae-sdlc backend doctor               # credential source, reachability, required tools, mapping
ae-sdlc status --blocked             # blocked work and reasons
ae-sdlc unblock ID                   # BLOCKED -> READY, once the cause is resolved
ae-sdlc work get ID                  # one item as JSON
ae-sdlc work recover                 # finish owed updates and list what remains
```

## Known limitations

- Credential mode `600` protects against commits and other OS users. It does not stop a coding agent running as the same user with shell access from reading the file, including the temporary file of an interactive run.
- Jira and Linear have no conditional writes. Status and revision are re-read before a spec starts, but runners on different machines can still race; run one per project.
- Edits made during an agent run are reported, not merged. Detection relies on the tracker's update time, so a comment or other activity on the item can also be listed.
- A Jira workflow without a direct transition to a mapped status fails with an error; the workflow is never changed for you.
- Only one backend is active per workflow. There is no migration or synchronization between backends.
- The local backend has no comments.
- Runs are sequential: `parallelism` must be 1.
