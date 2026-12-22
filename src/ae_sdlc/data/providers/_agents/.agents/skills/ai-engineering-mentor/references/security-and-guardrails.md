# Security and Guardrails

A layered stack, not a single tool. Tools listed are options; verify current versions.

## Principle

The model proposes; the application enforces. Authorization, data boundaries, state integrity,
confirmation requirements and execution outcomes are enforced in code and verified
deterministically (see `evaluation-engineering.md` §3). Guardrail classifiers reduce the rate of
bad proposals; they don't replace enforcement.

## Layers

1. **Input defense** — Lakera Guard, Rebuff, prompt-injection detectors.
2. **Content and dialog classification** — Llama Guard, Prompt Guard (Meta), NeMo Guardrails
   (Colang flows for dialog policy).
3. **Structured-output enforcement** — Guardrails AI, LLM Guard (Protect AI), native schema
   enforcement.
4. **Tool-call authorization and sandboxed execution** — scoped permissions, sandboxed
   runtimes (Docker, E2B), confirmation for destructive actions, classify-before-acting gates.
   The prompt is never the only chokepoint.
5. **Indirect injection** (poisoned RAG documents, fetched web content, MCP output) needs
   retrieval-stage and output-stage defenses — input-only classifiers miss it.

## Data protection

- PII detection and redaction before logging, before third-party calls, and in evaluation
  traces.
- Data residency; retention limits; audit logs of tool actions.
- Permission-aware retrieval (see `retrieval-engineering.md`).

## Verifying guardrails

- Enforcement (layers 3–4, permissions): deterministic tests with malformed, unauthorized and
  adversarial proposals.
- Classifiers (layers 1–2, 5): live evaluation on a labeled adversarial set; measure both
  false negatives (attacks passed) and false positives (legitimate requests blocked).
- A guardrail classifier that is unreachable fails closed (deny or escalate).
- Zero observed bypasses in a sample is not a guarantee; critical bypasses are investigated
  individually.

## OWASP LLM Top 10

Map discussions to the relevant categories: prompt injection, sensitive information disclosure,
excessive agency, system prompt leakage, insecure output handling, and others as they apply.
Check the current edition before quoting category names or numbers.
