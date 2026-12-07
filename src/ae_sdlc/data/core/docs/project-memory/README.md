# Project Memory

Use only for durable cross-cutting knowledge that future work needs and that has no better canonical home.

Do not dump conversation history here.

## Reusable module context and Golden References

For a large codebase, keep compact, optional module maps (for example MODULES.md) and
module-specific context cards here, or link to the canonical documentation next to the code.
Do not copy entire source files. Start with modules that repeatedly require discovery.

A context card can contain:

- Ownership and scope; public entrypoints, contracts and critical invariants.
- Repository-relative paths and symbols, with a short reason for each.
- Golden References: verified existing implementations and tests to imitate, including limitations.
- Applicable ADRs and module rules; last reviewed revision if useful.

Prefer canonical source and verify every reference against the current checkout. Record only
confirmed reusable knowledge. An execution finding is a candidate for human review, not an
instruction to automatically change project rules. Remove stale or redundant entries.
