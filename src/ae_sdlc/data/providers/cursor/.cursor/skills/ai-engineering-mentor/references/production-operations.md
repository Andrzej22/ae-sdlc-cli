# Production Operations

## Reliability policy

Decided at system level; the mechanics live in the adapter (pragmatic-architect, if installed).

- Rate limits and 429s: backoff with jitter, per-tenant token budgets.
- Per-stage timeouts and an overall request deadline.
- Circuit breakers on providers and slow tools.
- Multi-provider fallback: prompts and evaluation results are not automatically portable —
  each fallback path is a configuration that needs its own evidence.
- Which tools must be idempotent, and the retry budget per call type.
- Degraded modes: what the product does when the model is unavailable (cached answer, smaller
  model, human handoff, honest error).

## Versioning

- Prompts, model ids and versions, inference parameters, tool schemas, retrieval configuration,
  datasets and graders are versioned configuration. Together they form the configuration
  fingerprint that evaluation evidence is tied to (`evaluation-engineering.md` §11).

## Rollout and rollback

- Shadow (run the candidate, don't serve it) → canary (small share of traffic) → A/B or full
  rollout.
- Rollback is a configuration flip with a pre-agreed trigger metric and owner.
- Provider model updates are rollouts too: pin versions where the provider allows it and treat
  an unpinned update as an unplanned rollout.

## Monitoring and drift

- Track per capability: quality proxies (judge scores on sampled traces, user feedback, task
  success), latency (P50/P95/P99, TTFT), cost per request, refusal and escalation rates, error
  and fallback rates.
- Drift monitors on input distribution and retrieval results; alert on shifts, not only on
  errors.
- Tracing with a correlation id across model calls, retrieval and tools; OpenTelemetry +
  OpenInference where possible.

## Incidents and escaped regressions

- Reproduce with trace replay first (`evaluation-engineering.md` §8): if it reproduces without
  the model, it's a deterministic defect.
- Classify the failure (§7 there) before deciding the fix.
- Every escaped regression becomes a dataset case and, where possible, a lower-layer test, so
  the same class is caught earlier next time.
