---
name: prepare-work
description: Turn a prompt or existing product item into the minimum durable epic/spec artifacts needed for implementation. Ask blocking questions when needed; do not implement application code. Use only when explicitly invoked as /prepare-work.
disable-model-invocation: true
---

# Prepare Work

## Goal

Convert intent into the smallest useful implementation contract.

The default executable artifact is a **spec**, not a story/task hierarchy.

## Supporting skills

Load by reading the skill's SKILL.md (or invoking it). Use them as knowledge sources, not personas:
no mentoring, quizzing, or mock-interview behavior. Any question they
surface goes through the blocking-question rule (step 3).

- `pragmatic-architect` — only for material design, boundary or contract decisions.
  Reuse project patterns for routine changes. Output → spec "Design & Boundaries".
- `ai-engineering-mentor` — only if the work touches LLM calls, agents, RAG,
  embeddings, evals, guardrails, or AI streaming UI. Output → spec "AI Design".

Precedence: this skill's rules (minimal artifacts, no story/task hierarchy,
no application code) override anything the supporting skills suggest.

## Implementation-ready contract

Resolve material ambiguity before broad discovery. Separate confirmed requirements from assumptions,
identify non-goals, affected contracts and invariants. Ask only blocking questions; leave
conventional implementation choices to execution.

Choose the smallest preparation depth that resolves actual uncertainty:

- Lightweight: local change within a known pattern; identify relevant source and tests.
- Standard: feature within existing boundaries; establish contracts, reference patterns and evidence.
- Deep: new or changed structural contracts, cross-module changes, security, AI or migrations;
  resolve material design trade-offs, dependencies and failure modes before READY.

Use relevant module context and Golden References from project memory, verifying against current
source. Record bounded discovery in the spec's Implementation Context: repository-relative paths,
symbols, why they matter, tests, module rules/ADRs, and revision or working-tree caveat if known.
Prefer pointers over copied source. Never invent paths; record gaps explicitly.

For new or materially changed contracts, define a compact skeleton in the spec: typed signatures,
ownership, inputs/outputs, errors, invariants and integration boundaries as applicable. Reuse
existing contracts otherwise. Do not write application code or create speculative interfaces.

Before publishing READY, confirm the observable outcome, material product/design decisions,
scope, relevant invariants, bounded starting point and verifiable acceptance criteria. No unresolved
material decision is delegated to execution. Keep DRAFT if one remains. Handle missing verification
capability according to the existing policy. Omit irrelevant empty sections, not substantive rules.
Do not introduce another readiness agent or artifact.

Native provider subagents are optional for discovery or analysis under project/provider
permissions. Prefer bounded tasks with paths/symbols, evidence and uncertainty. The preparation
phase writes no application code, and the primary agent owns the spec, verifies critical findings
and publishes work. Prefer direct discovery for small tasks.

## Procedure

1. Find existing work once, before creating anything: `ae-sdlc work lookup "<keywords>"`, and `ae-sdlc work get <ID>` for an item named in the request.
2. Separate confirmed requirements, constraints, assumptions, risks, dependencies, non-goals, and blocking questions.
3. Ask only questions whose answer materially changes behavior, permissions/security, data handling, compatibility, destructive behavior, or scope.
4. In non-interactive mode, never invent a blocking decision. Persist the question and return `NEEDS_INPUT`.
5. Prefer the smallest artifact shape:
   - a coherent feature that one spec covers -> a single standalone spec, without an epic;
   - genuinely independent implementation chunks -> epic + multiple specs (an epic needs at least two specs: on Linear it becomes a Project, which must not hold a single issue).
6. Do **not** mechanically create stories/tasks for backend/frontend/database/tests.
7. For any feature touching an entity, design the client-facing API (see "Client API Design Rule" in AGENTS.md): CRUD completeness, access management, role/permissions in responses, list filtering/pagination, error codes. Record it in the spec's "API Surface" section and list deferred endpoints explicitly.
8. Write observable acceptance criteria and relevant negative/boundary behavior. Assign each criterion to the verification stage that proves it, and record the minimum sufficient evidence for that stage (see Verification Planning). A criterion that spans stages needs separate evidence for each.
9. Mark a spec `READY` only when implementation can proceed without inventing material product behavior. A missing verification capability, recorded explicitly, is not by itself a blocking question.
10. Write the content as JSON to `.ae-sdlc-runtime/publish.json` (format below) and run `ae-sdlc work publish --json-file .ae-sdlc-runtime/publish.json`. It works the same on every backend. Do not write epic/spec files under `docs/product/` yourself.
11. Use the IDs and URLs the command returns; never invent an ID. On a non-zero exit, nothing is confirmed except what `partial` lists: fix the cause and publish the same document again, which does not duplicate work.
12. Stop before application-code implementation.

## Verification Planning

Every specification must define the minimum sufficient evidence required to establish its acceptance criteria. The spec states the behavior and the evidence. `.ae-sdlc/verification.toml` states how and when that evidence is collected. Do not put executable commands in the spec.

Separate verification requirements into:

- **Implementation verification:** evidence required before the selected implementation can be considered complete.
- **Batch validation:** evidence required to establish integration and cross-component compatibility.
- **Release qualification:** evidence required before deployment or feature enablement.

Assign every acceptance criterion to the stage that proves it. When a criterion spans more than one stage, record separate evidence for each stage.

Determine verification scope from behavioral impact, affected contracts, risk, and project verification policy. These profiles are five ways to choose that scope, not five workflows. V4 combines with another profile when both apply, for example `V3+V4` for a security-sensitive prompt change.

| Profile | Change type | Implementation verification |
|---|---|---|
| V0 | Documentation, mechanical changes | Relevant static checks |
| V1 | Deterministic application logic | Unit, contract, relevant integration |
| V2 | AI runtime and orchestration | Deterministic tests, scripted models, replay |
| V3 | AI capabilities, prompts, extraction, retrieval | Targeted live evals and deterministic tests |
| V4 | Security, privacy, data integrity | Relevant mandatory security and invariant tests |

Do not require global live evaluations or full release qualification for ordinary implementation specifications.

When a specification changes model-facing behavior, include targeted model-quality evidence at the implementation stage where necessary to establish functional correctness.

Security, authorization, privacy, data integrity, and destructive-operation invariants must not be deferred solely to reduce development cost.

Prefer existing tests and verification commands over introducing redundant checks.

For each required verification activity, identify its purpose, execution stage, and expected evidence.

Record the implementation evidence on the spec, not only in prose. `required_checks` lists the check ids the implementation result must include. `implementation_verification: not_required` is the only way to require none. Set one of them. A missing declaration does not mean none are required. An id is letters, digits, `.`, `_`, or `-`.

Do not invent unsupported commands or evaluation infrastructure. Missing verification capabilities must be recorded explicitly.

Keep specifications proportional to the complexity and risk of the requested change. Omit verification stages the change does not need.

## Complexity estimate

Suggest a `complexity` for every spec. Estimate how hard it is to implement correctly, not how long the spec is:

- `easy`: a local change that follows an existing pattern, with little to decide.
- `medium`: a feature within existing boundaries that touches several places or needs some design judgment.
- `hard`: new or changed structural contracts, cross-module work, migrations, concurrency, security, or subtle failure modes.

When torn between two levels, choose the higher. The estimate is advisory: it helps a person choose a model. It never
changes scope, acceptance criteria, or required evidence, and it never blocks `READY`. Keep a value a person has set.

## Publish format

```json
{
  "epic": {"title": "...", "description": "<Markdown>", "status": "READY"},
  "specs": [
    {"ref": "api", "title": "...", "description": "<Markdown>", "status": "READY", "complexity": "medium"},
    {"ref": "ui", "title": "...", "description": "<Markdown>", "status": "DRAFT", "depends_on": ["api", "ENG-12"]}
  ],
  "blocking_questions": ["..."]
}
```

- `epic` is optional; `{"epic": {"id": "ENG-1"}}` adds the specs to an existing epic.
- `description` is the complete document, following the sections of `docs/product/_templates/spec.md` or `epic.md`, without the frontmatter. Record blocking questions in its "Blocking Questions" section.
- `status` is `DRAFT` or `READY`, default `DRAFT`. While `blocking_questions` is non-empty, the command stores `READY` as `DRAFT`.
- `depends_on` holds the `ref` of an earlier spec in this document, or the ID of existing work.
- `required_checks` is a list of implementation check ids. `implementation_verification` may be `not_required`. Set one of them on every spec. They name evidence, not commands.
- `complexity` is `easy`, `medium`, or `hard`. Specs only, optional, advisory.
- To change existing work, give its `id` and only the fields that change. An item returned with `"reused": true` already existed and was left unchanged.
- IDs are assigned by the active backend (`SPEC-001` locally, the provider's key remotely).

## Final response

Report the IDs and URLs returned by the publish command, ready spec IDs, the suggested complexity of each spec, and any blocking questions.

When an output schema is supplied, satisfy it exactly.
