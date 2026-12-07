# Security and unattended deployment

AE-SDLC is a thin driver for external coding agents, not a security sandbox.
Treat autonomous shell access and tracker text as potentially dangerous. The operator
must provide a real isolation boundary, restrict credentials and review generated changes.

## Project-owned permissions

AE-SDLC ships permissive defaults and does not enforce a tool/command denylist.
Native tools (including web research), hooks, commands, plugins and agents are
available subject to the provider and project policy. Owners can harden them.

| Provider | Bundled headless behavior | Where to tighten |
| --- | --- | --- |
| Claude Code | acceptEdits; Bash, WebFetch and WebSearch pre-approved | .claude/settings.json, scripts/ae-sdlc/providers/claude.py |
| Codex | Default project-edit workspace profile, network enabled; adapter does not force a profile | .codex/config.toml, .codex/rules/ |
| Cursor | force/trust, provider sandbox disabled | .cursor/cli.json, .cursor/sandbox.json, provider adapter flags |
| OpenCode | auto approvals; same project permissions in direct/background runs | opencode.json, provider adapter flags |
| Antigravity | dangerously-skip-permissions | provider adapter, native settings |

JSON has no comment syntax: use this guide rather than adding unsupported keys
or comments to settings.json, cli.json, sandbox.json or opencode.json. Codex TOML/rule
templates and adapter comments identify hardening points. For example, add native
deny/ask rules for secret files, remote pushes and infrastructure changes, restrict
shell/network and filesystem access, or remove permissive CLI flags as appropriate.
Check the provider's version-specific precedence and behavior; adding a deny rule
alone does not establish OS isolation. Native delegation follows project policy.

Tracker credentials are removed from background coding agent and deterministic check
environments. This does not isolate files: an agent running as the same OS user may
be able to read credential files, .env or temporary interactive credential files.
Mode 600 protects against other OS users, not the same user. Interactive work
commands need backend access.

Spec and comment text can contain prompt injection. Treat them as untrusted data.
Keep accepted requirements in reviewed specs. Batch validation and qualification
commands come only from the project policy. Review changes to agent instructions,
skills, adapters and verification policy as carefully as application code.

### Upgrading from older bundled rules

Init preserves existing files. To adopt permissive defaults, merge the reported
sidecars for provider settings, adapters, rules, AGENTS.md, skills and validator.
Remove former bundled WebFetch/WebSearch denials, OPENCODE_PERMISSION override,
credential-file/command denylists and forced permission profile only where they
were not intentional project hardening. Do not blindly replace project policy.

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
or verify isolation. Without it, workflow and explicit remediation warn and proceed.
Set AE_SDLC_REQUIRE_SANDBOX=1 to refuse unattended agent execution without a declaration.
The legacy --allow-unsandboxed flag remains an explicit per-run workflow override
of that opt-in policy. Remediation has no such flag. Headless prepare-work and
execute-work are not covered by the unattended policy. The workflow report records
declared or unsandboxed; neither is independent evidence of actual isolation.

## Operational response

If a run makes unexpected changes, stop scheduling, preserve reports and inspect
the isolated checkout. Revoke exposed credentials if necessary. Reconcile tracker
state using work recover only after understanding the recorded outcome and partial
edits. Do not automatically push or merge generated code.

For credential sources and status mapping see [Work backends](WORK_BACKENDS.md).
For step-by-step operation and recovery see [Workflow guide](WORKFLOW_GUIDE.md).
