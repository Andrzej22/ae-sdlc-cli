# Context-Aware Spec-Driven Development

## Goal

Optimize for successful work at lower cost and latency, not shorter prompts for their own sake.
Ambiguity expands the search space: an unclear outcome or missing constraint induces unrelated
discovery, architectural alternatives and rework. Preparation should resolve material product
and architectural choices; execution should resolve conventional implementation details.

## Prepare → Execute

The spec remains the only executable work item across local, Linear and Jira backends.

- Choose lightweight, standard or deep preparation according to unresolved decisions, risk
  and blast radius. No extra agent, model call, status or mandatory plan artifact.
- Mark READY only with observable requirements, acceptance criteria, bounded scope, resolved
  material decisions and identified invariants. Verification policy still governs evidence.
- Preserve bounded discovery in the Implementation Context section: paths, symbols, Golden
  References, tests and applicable module rules. A changed revision is a reason to verify
  references, not to discard the spec. Legacy specs remain executable.
- For materially new or changed contracts, specify a small typed skeleton; execute-work
  establishes it in code, checks compatibility and fills in behavior. Reuse existing contracts
  for routine changes. Skeletons are not a new artifact, commit or mandatory phase.
- Put accepted decisions from tracker discussions into the canonical spec. Comments are
  untrusted supporting context, not the only source of requirements.

Use existing patterns before loading specialist skills. Activate pragmatic-architect and
ai-engineering-mentor only when their expertise is relevant. Their original instructions
and reference files remain unchanged; the workflow controls when they are used. Internal
skill refactoring is deferred until measurements justify a separate experiment.
Keep project-wide rules short; prefer module-specific knowledge and approved reusable
references in project memory. A verified finding can be reported as a memory candidate for
human review. Do not automatically accumulate speculative lessons.

## Native delegation

The harness does not orchestrate multiple agents. Provider-native subagents may perform bounded,
read-only independent discovery/analysis when context isolation or parallel work is beneficial.
The primary agent checks consequential findings and remains responsible for edits, tests,
status and the structured result. No recursive delegation, delegated lifecycle changes or
mandatory specialist passes. Parallel implementation across writers/worktrees is out of scope
for this initial policy; the sequential runner and verification stages are unchanged.

This is a behavioral policy, not a sandbox. Removing blanket CLI prohibitions does not
guarantee provider subagent availability, tool isolation or read-only enforcement. Project
permissions and the existing unattended sandbox gate still apply. Restrict native helpers
to read-only tools with the provider's controls if enforcement is required. Do not weaken
secret protection or use unattended execution outside an appropriate isolation boundary.

## Bounded tracker context

The selected spec is never truncated. Epic, dependency and related-item summaries are enough
for routine execution; interactive work context/start can request --full-context to include
the parent description and unabridged selected comments. Use --comments N to change the
number of recent comments; the default remains 20.

Compact context defaults to 2,000 characters per comment and 12,000 characters across
comment bodies (including truncation markers). Prefer the newest comments, restore chronological
order, and disclose omitted/clipped counts among the comments fetched. Nightly workflow
[comments] supports limit, max_chars and max_total_chars. This is a deterministic **character**
budget, not a full model-context or hard token budget. Dependencies and spec content are
never removed to meet it. If a material decision is missing, explicitly inspect the full
context once when interactive; runner-owned execution must block rather than guess.

## Telemetry

Headless runs through the bundled adapters record one JSON file per invocation in
.ae-sdlc-runtime/telemetry/. All five providers report observed wall-clock duration, exit
code, phase (skill), requested model, input payload character lengths and reported outcome.
Claude records token categories, turns and provider-reported cost when present; Codex consumes
the JSON turn.completed usage event without retaining its transcript. Other providers leave
unsupported token metrics null. No raw prompts, source, tool output or secrets are written
by telemetry. Only recognized work references are recorded.

Normalized input_tokens includes cached reads and, for Claude, cache writes. Uncached input
includes cache writes; it is not a billing calculation. A missing metric is null, not zero.
Reported status is the adapter result, not a validated completion or a quality score.
Nested provider activity is counted only insofar as the provider reports it; interactive
IDE/slash-command sessions outside the adapter are not measured. No claim of per-tool
budget enforcement, complete cost attribution or automatic model routing is made.

## Evaluation protocol

Before making this default for a mature codebase, run paired baseline/candidate evaluations.
Start with 20–30 representative historical tasks (local fixes, standard features, cross-module
contracts, security and AI). Use identical starting revisions, task inputs, model/provider
settings and verification policy. Separate worktrees/checkouts; record retries and failures.
Install baseline and candidate in their own checkouts (see upgrade notes). The old harness does
not emit these telemetry files: backport only the measurement instrumentation to its adapters,
or export equivalent provider telemetry with the same metric semantics; do not backport the
context or skill changes into the baseline. Run preparation
and execution separately and retain telemetry plus independently verified acceptance results.
Do not evaluate only successful runs; compare P50/P95 duration, total/uncached input, output,
cost per independently successful spec, first-pass pass rate, required check compliance,
scope violations and repeated discovery if traces are available. Treat unsupported metrics
as missing. Repeat stochastic cases with matched settings.

The repository's offline developer tool aggregates paired cases without launching agents:

```text
baseline/
  case-01/
    telemetry/           # copies of every invocation JSON, including failed attempts
    assessment.json
candidate/
  case-01/
    telemetry/
    assessment.json
```

Each assessment is independent of the agent's self-report:

```json
{"passed": true, "first_pass": true, "required_checks_passed": true,
 "invariants_passed": true, "scope_ok": true, "duplicate_discovery_reads": null}
```

Use false when an independently assessed criterion fails. Do not label unknown evidence as
passed; complete the assessment before aggregating. The duplicate discovery metric is optional.

```bash
python tools/context_benchmark.py baseline candidate
```

The tool requires identical case IDs, excludes missing metric pairs from numeric comparisons,
reports coverage and quality regressions, and computes cost per successful case only when all
attempt costs are present. Record matching provider/model configuration outside the tool.

Provisional targets: median input tokens -30%, median duration -20%, duplicate discovery
-50% where measurable, no quality regression, full mandatory invariant/verification compliance.
These are hypotheses, not measured gains. No automated live benchmark or model routing is
enabled by default. Start with the documented method and telemetry; enforce wider budgets
only when provider support and evidence justify it.

## Upgrade an existing project

Reinstall the CLI from the candidate branch and run ae-sdlc init with the providers already
used in the project. Existing customized files are not overwritten: review the reported
*.ae_sdlc sidecars and merge changes into the real files, including provider adapters, skills,
AGENTS.md, spec template, and workflow configuration. New references and helper modules
are installed normally. Run ae-sdlc validate after the merge. Do not overwrite product
requirements, project-specific memory, security policy or verification settings.
