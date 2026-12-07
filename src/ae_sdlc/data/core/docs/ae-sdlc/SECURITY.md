# Security and unattended deployment

AE-SDLC is a thin driver for external coding agents, not a security sandbox.
Treat autonomous shell access and tracker text as potentially dangerous. The operator
must provide a real isolation boundary, restrict credentials and review generated changes.

## Current security model

| Provider | Bundled headless behavior | Where to tighten |
| --- | --- | --- |
| Claude Code | acceptEdits, Bash allowed; web tools denied in the headless adapter invocation | .claude/settings.json, scripts/ae-sdlc/providers/claude.py |
| Codex | project-edit permission profile, workspace writes and network enabled | .codex/config.toml, .codex/rules/, provider adapter |
| Cursor | force/trust, provider sandbox disabled | .cursor/cli.json, .cursor/sandbox.json, provider adapter |
| OpenCode | auto approvals; background permission overlay with deny rules | opencode.json, provider adapter |
| Antigravity | dangerously-skip-permissions | provider adapter |

Provider versions and permission behavior vary. Inspect your installed provider
configuration and CLI before relying on any restrictions. Native subagents are optional,
but the read-only delegation instruction is a behavioral rule, not tool enforcement.
Do not assume subagents inherit a stronger sandbox than the primary agent.

Tracker credentials are removed from the environment passed to background coding agents
and deterministic checks. This does not isolate files: an agent running as the same OS
user may be able to read the credential file, .env, or temporary interactive credential
file. Mode 600 protects against other OS users, not the same user. Filename deny rules
are not a filesystem boundary. Interactive work commands need backend access.

Spec and comment text can contain prompt injection. Treat them as untrusted data.
Keep accepted requirements in reviewed specs; do not promote tracker text into shell
commands. Batch validation and qualification commands come only from the project policy.
Review changes to agent instructions, skills, adapters and verification policy as carefully
as changes to application code.

## Isolation checklist

Before unattended execution:

- Use a dedicated disposable clone or workspace, not the main development checkout.
- Run as non-root inside a real container or VM; do not mount the host home, SSH agent,
  Docker socket, cloud credentials or unrelated repositories.
- Provide only the provider authentication material and scoped tracker credentials needed
  for this job. Prefer dedicated low-privilege accounts. Never mount production secrets.
- Restrict egress to required provider/model and tracker endpoints plus explicitly approved
  development services. Block access to production systems and host/internal networks.
- Provision dependencies and required local test services. Use test databases and fixtures,
  not production data. Configure checks to be non-mutating with respect to tracked source.
- Use a writable isolated checkout and retain runtime reports/logs securely.
- Prevent concurrent runs against the same project even from different machines.
- Review resulting code, test evidence and reports before committing, pushing or releasing.

## Container launch pattern (illustrative)

AE-SDLC does not ship a container image, network policy or authentication bootstrap.
Build your own image containing Python 3.11+, Git, ae-sdlc, the selected authenticated
provider CLI and product dependencies. Prepare a dedicated clone with a valid HEAD,
owned by the container's non-root user. Ensure its installed harness and verification
commands work. Configure restricted network and inject only dedicated credentials using
your deployment platform; do not bake secrets into the image or pass them as CLI args.

Once those prerequisites have been configured, the following illustrates a Docker
invocation. The image and network names are placeholders you must provision; the network
name alone does not enforce an allowlist. This example assumes a Linux host:

```bash
docker run --rm \
  --user "$(id -u):$(id -g)" \
  --cap-drop ALL \
  --security-opt no-new-privileges \
  --network ae-sdlc-restricted \
  --mount type=bind,source=/absolute/path/to/disposable-clone,target=/workspace \
  --workdir /workspace \
  --env AE_SDLC_SANDBOX=1 \
  your-ae-sdlc-runner-image \
  ae-sdlc --provider claude workflow nightly EPIC-001 --max-specs 1
```

Use a non-root host UID, substitute the real checkout and scope, and configure a writable
provider home/auth location within the container. The example deliberately omits
provider-specific authentication and credential injection. It is not a ready-to-run
secure deployment and does not by itself enforce network or credential isolation.
A VM with equivalent isolation is also suitable. If using a Git worktree rather than
a clone, its Git metadata must be accessible inside the boundary without exposing
unrelated repositories.

AE_SDLC_SANDBOX=1 tells the runner that isolation already exists. It does not create
or verify that isolation. Without it, unattended workflow refuses to start unless
--allow-unsandboxed is supplied explicitly. That opt-out records an unsandboxed run
and is not recommended for routine unattended execution.
Headless prepare-work and execute-work are not covered by this unattended gate.

## Operational response

If a run makes unexpected changes, stop scheduling, preserve reports and inspect
the isolated checkout. Revoke exposed credentials if necessary. Reconcile tracker
state using work recover only after understanding the recorded outcome and partial
edits. Do not automatically push or merge generated code.

For credential sources and status mapping see [Work backends](WORK_BACKENDS.md).
For step-by-step operation and recovery see [Workflow guide](WORKFLOW_GUIDE.md).
