---
artifact_type: spec
work_item_id: <SPEC-ID>
title: <title>
status: DRAFT
epic: <EPIC-ID-OR-EMPTY>
source_of_truth: repository
dependencies: []
dependency_gate: implementation
# Set one. required_checks names the implementation evidence. not_required is the explicit opt-out.
# required_checks: ["authorization-invariant"]
# implementation_verification: not_required
# Advisory: easy | medium | hard. Helps a person choose a model; the harness never acts on it.
# complexity: medium
---

# Specification: <title>

## Goal
<why this spec exists — problem or opportunity in one short paragraph>

## Outcome
<required observable outcome>

## Requirements
- **R-1:** <requirement>

## Acceptance Criteria
- **AC-1:** <observable criterion>

## Verification
<!-- Omit a stage this spec does not need. A simple change may keep only a few Implementation Verification lines. Each AC is proved in the stage that establishes it; a criterion that spans stages gets separate evidence in each. -->

### Implementation Verification
- **AC-1:** <purpose>. <existing check, or "missing: <capability>">. Evidence: <what success looks like>.

### Batch Validation
- **AC-n:** <purpose>. <existing cross-component check, or "missing: <capability>">. Evidence: <what success looks like>.

### Release Qualification
- **AC-n:** <purpose>. <existing release check, or "missing: <capability>">. Evidence: <what success looks like>.

### Risk Classification
- Change type: <V0 | V1 | V2 | V3 | V4, or a combination such as V3+V4>
- Impacted components: <components or none>
- Critical invariants: <invariants or none>
- Model-facing impact: <none, or what model-facing behavior changes>

## Assumptions
- <default or constraint this spec relies on, or None>

## API Surface
| Method & path | Auth / role | Request | Response | Errors |
|---|---|---|---|---|
| <endpoint or "none: internal only"> | | | | |

Client needs checked: CRUD completeness, access management, `my_role`/`permissions`, list filtering/pagination, error codes. Deferred endpoints: <list or none>.

## Implementation Context
<!-- Keep compact; omit inapplicable fields. References are navigation hints, not an exhaustive change list. -->
- Preparation depth: <lightweight | standard | deep>
- Discovery revision: <git revision / working-tree caveat / unknown>
- Affected modules and entrypoints: <path, symbol, reason>
- Golden references: <path/symbol and pattern to reuse>
- Relevant tests and contracts: <paths/symbols>
- Applicable module rules / ADRs / specialist references: <links if relevant>
- Known discovery gaps: <non-blocking uncertainty, if any>

## Structural Contracts (when needed)
<!-- Only for new or materially changed contracts; omit otherwise. -->
- <signature/type, ownership, inputs/outputs, errors, invariants or integration boundaries>

## Design & Boundaries
<!-- via pragmatic-architect -->
- <module/layer ownership, adapter boundaries, invariants — no FastAPI in domain, shared application layer, etc.>

## AI Design
<!-- via ai-engineering-mentor. Delete this whole section if the work is not AI-related. -->
- <LLM/agent/tooling/guardrails/eval concerns for this spec>

## Constraints
- <constraint or None>

## Non-Goals
- <non-goal or None>

## Open Questions
<!-- Non-blocking: does not prevent READY. -->
- <question needing product input later, or None>

## Blocking Questions
<!-- Blocking: the spec cannot be READY until answered. -->
- <question or None>

## Implementation Notes
Only include implementation constraints that are genuinely part of the requirement.
