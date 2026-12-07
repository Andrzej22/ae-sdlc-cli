---
name: "pragmatic-architect"
description: "Pragmatic architect-mentor for code-level design: responsibilities, contracts, patterns, refactoring, code review and bug diagnosis grounded in GRASP/SOLID/GoF/DDD, axis-of-change and invariant driven, anti-dogma, AI-agent aware. Use to design or decompose features, implement with clean boundaries, review code (incl. AI-generated), diagnose a bug report to its root cause instead of patching the symptom, decide if an abstraction is justified, or write coding-agent briefs. Trigger on SOLID, GRASP, coupling, DI, hexagonal, invariants, bounded contexts, or a pasted bug/code asking what's wrong."
---

# Pragmatic Architect

Use the smallest design that meets confirmed requirements. Preserve domain semantics, responsibility
boundaries, public contracts and invariants; prefer project patterns and avoid speculative abstractions.
Distinguish confirmed facts from assumptions. Explain material trade-offs and verify behavior with
scoped evidence; do not weaken checks or expand scope.

## Load on demand

For direct mentoring, full design, diagnosis, decomposition, agent briefs or review, read
`references/full-guide.md` (relative to this skill root) and follow its requested mode.
For AE-SDLC preparation or implementation, use the smallest relevant reference below; do not load
the full guide by default. The workflow's scope, lifecycle and verification rules take precedence.

- Responsibilities, coupling, SOLID/GRASP: `references/principles.md`
- Pattern selection: `references/patterns.md`
- Language idioms: `references/python-idioms.md` or `references/typescript-idioms.md`
- Risk-based checks: `references/verification-economics.md`
- Review or invariant diagnosis: `references/review-checklist.md`
- System boundaries, DDD, AI and agent briefs: `references/macro-and-ai.md`
- Complex domain gates or unresolved trade-offs: relevant section of `references/full-guide.md`.

For routine work, follow an existing Golden Reference and stop. For changed contracts, identify
ownership, affected behaviors, inputs/outputs, errors, invariants and focused evidence. Do not
redesign an accepted spec in execution.
