---
name: work-status
description: Inspect durable epic/spec state without implementation. Prefer the deterministic status command so no LLM reasoning is spent reconstructing workflow state.
disable-model-invocation: true
argument-hint: "[EPIC-or-SPEC | --ready | --blocked]"
allowed-tools: Bash(ae-sdlc status:*)
---

# Work Status

Use:

```bash
ae-sdlc status <EPIC-or-SPEC>
```

or:

```bash
ae-sdlc status --ready
ae-sdlc status --blocked
```

This is a deterministic query of the active work backend and of checkpoint evidence under `.ae-sdlc-runtime/checkpoints/`. It prints implementation counts, validation, qualification, and release readiness when a checkpoint exists. Do not implement code.
