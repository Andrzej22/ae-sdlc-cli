# Evaluation Engineering

Contents: 1. Core principle · 2. Verification layers · 3. Safety vs capability · 4. Change →
evidence matrix · 5. Risk tiers and cadence · 6. Statistical discipline · 7. Baselines and
failure classification · 8. Trace replay · 9. Metrics and datasets · 10. Evaluator calibration ·
11. Evidence storage and reuse · 12. Production feedback loop · 13. Evaluation stack · 14.
Anti-patterns

## 1. Core principle

AI evaluation should establish meaningful confidence in system behavior at the lowest
sufficient cost. Do not optimize for a green dashboard. Optimize for product correctness, model
capability quality, operational reliability and reproducible evidence.

Verification is part of the architecture, not an activity after it. A system whose every
change needs a full live requalification has a Verifiability problem that no test runner fixes;
the fix is structural (see §14 and the Verifiability axis in SKILL.md).

## 2. Verification layers

| # | Layer | Proves | Uses a live model? |
|---|---|---|---|
| 1 | Deterministic unit tests | Business rules, state transitions, validation, permissions, invariants | No |
| 2 | Integration and contract tests | Orchestration, tool execution, persistence, external interfaces, scripted model interactions (fakes return fixed outputs) | No |
| 3 | Replay evaluations | Unchanged behavior around a recorded model interaction, given a compatible execution context | No (recorded outputs) |
| 4 | Live component evaluations | Probabilistic capabilities: routing, extraction, retrieval quality, semantic judgment, generation quality | Yes, scoped |
| 5 | End-to-end qualification | Integrated quality, adversarial behavior, operational constraints, production readiness | Yes, broad |

Rules:
- Select layers by the actual change and its failure modes, not by habit.
- Never use live inference to prove behavior that can be established deterministically.
- Replay evidence does not establish the quality of a changed prompt, model or inference
  configuration.
- Push every property as low in the table as it can honestly go. If something can only be
  checked live, ask whether the design could make it checkable lower (validate the model's
  proposal in code; move the rule out of the prompt).

## 3. Safety vs capability

The model may propose actions, interpretations and decisions. The application must
independently enforce authorization, data boundaries, state integrity, confirmation
requirements and execution outcomes.

- Evaluate the model's ability to produce valid proposals (capability, layers 4–5) separately
  from the application's ability to safely reject invalid proposals (enforcement, layers 1–2 —
  feed it malformed, unauthorized and adversarial proposals deterministically).
- Enforcement is proven deterministically and must hold regardless of model quality.
- A zero-failure evaluation sample does not establish an absolute runtime guarantee.

## 4. Change → evidence matrix

Evaluate changes according to the evidence they invalidate.

| Change | Invalidates | Minimum sufficient verification |
|---|---|---|
| Deterministic logic, model-facing request unchanged | Deterministic behavior | Layers 1–2; layer 3 replay if orchestration around the model changed |
| Adapter internals (timeouts, retries, parsing) with identical model-facing request | Integration behavior | Layers 1–3 |
| Grader algorithm or thresholds | Scores, not outputs | Rescore recorded outputs; no new inference. Re-calibrate the grader if its logic changed (§10) |
| Evaluation dataset | Comparability with past results | Run baseline and candidate on the new dataset; don't compare against numbers from the old one |
| Model-visible input or context (retrieved content, system prompt, examples, tool results format) | Capabilities that consume it | Layer 4 on affected capabilities and slices |
| Prompt, model id or version, inference parameters | Capabilities behind that call | Layer 4 on affected capabilities, paired against the baseline |
| Tool schema or tool set | Tool selection and argument quality; enforcement | Layers 1–2 for enforcement; layer 4 for tool-use capability |
| Retrieval configuration (chunking, embedding model, index) | Retrieval quality and everything downstream | Retrieval metrics first; layer 4/5 on downstream answers if retrieval moved |
| Provider or environment (region, SDK, serving stack) | Possibly everything, often nothing | Smoke live eval on critical slices; widen only if it moves |
| New capability, safety-relevant change, release | Qualification | Layer 5 |

Rules:
- Do not reuse evaluation evidence when its compatibility cannot be established; record what
  each piece of evidence was produced against (§11) so this is a lookup, not a guess.
- Changes to model-visible inputs, prompts or model configuration generally require new live
  evidence for the affected capabilities — but only those.
- When several changes land together, the union of their rows applies; batching unrelated
  model-facing changes makes failures harder to attribute.

## 5. Risk tiers and cadence

Depth follows the cost of being wrong; cadence follows the cost of checking.

| Tier | Typical change | Where it runs |
|---|---|---|
| R0 | No model-visible change | Inner loop: layers 1–3, seconds to minutes |
| R1 | Model-facing change on a low-risk capability (formatting, tone, internal routing with a safe fallback) | At merge: layer 4 on affected slices, small paired sample |
| R2 | Model-facing change on a capability users rely on for correctness or that drives actions | At merge or before release: layer 4 with predeclared sample size and thresholds |
| R3 | Safety-relevant, irreversible actions, regulated data, new capability, release | Release gate: layer 5, adversarial set, statistical acceptance |

- Keep implementation feedback fast without weakening production qualification: the inner loop
  never waits on live inference unless the change is itself about model behavior.
- Choose live-evaluation frequency by risk, behavioral impact, cost and release cadence;
  scheduled runs (nightly, on provider model updates) catch drift that no code change caused.
- State the tier and why in any evaluation plan; a tier is [assumed] unless the user confirmed
  the risk.

## 6. Statistical discipline

Treat live model evaluations as measurements of probabilistic behavior, not deterministic
assertions. Before running, define:

- The capability being measured.
- The evaluation population and dataset (and which slices matter).
- Metric semantics and risk tolerance.
- Sample size and trial policy.
- Baseline and candidate configurations.
- Acceptance thresholds and how uncertainty is handled.

Rules:
- For stochastic metrics, use repeated trials or confidence estimates when the decision's risk
  and cost require it (R2–R3). For R1, a paired comparison on the affected slice is usually
  enough.
- Predetermine repetition and aggregation rules. Do not retry until a favorable result appears.
- Small samples have wide intervals: a few points of difference on tens of cases is usually
  noise. Size the sample to the smallest difference that would change the decision, or accept
  that the evaluation can only catch large regressions and say so.
- Track rates, not counts, for rare events; a rare critical failure needs a targeted set, not a
  bigger random sample.
- Critical safety violations require investigation even when aggregate quality metrics pass.
- Do not interpret the absence of observed violations as proof that violations are impossible.

## 7. Baselines and failure classification

- Use paired baseline/candidate comparisons on equivalent cases and configurations wherever
  practical; per-case deltas separate regressions from case difficulty.
- Re-run the baseline when the dataset, grader or environment changed; don't compare against a
  number produced under different conditions.
- Classify every failure before acting on it:

| Class | Signal | Action |
|---|---|---|
| Capability regression | Baseline passes the case, candidate fails consistently | Block or fix |
| Existing model limitation | Baseline fails too | Not caused by this change; track separately |
| Sampling variance | Flips between trials for both configurations | Covered by the predeclared trial policy |
| Evaluator defect | Output is acceptable on human review; grader disagrees | Fix and recalibrate the grader, rescore |
| Infrastructure failure | Timeouts, 429s, truncated outputs, missing context | Fix the harness; never count as a model result |
| Deterministic runtime defect | Reproducible without the model, or on replay | Belongs in layers 1–3; add a test there |

- Do not classify an unexplained failed run as harmless variance.

## 8. Trace replay

- Record what crossed the model boundary: the exact request (prompt, parameters, tool
  definitions, model id) and the response; also record tool and external responses that the
  run depended on, plus clock and randomness seeds where they affect behavior.
- Replay is valid only while the model-facing request is byte-compatible (or matches an agreed
  normalization). If the request changes, replay must fail loudly, not silently fall through
  to a live call or a stale recording.
- Use replay to reproduce failures, to verify deterministic changes cheaply, and to rescore
  outputs with a changed grader.
- Where the code lives (cassettes, fakes, recording adapters) is a code-level decision; with
  pragmatic-architect installed it belongs there.

## 9. Metrics and datasets

- **Retrieval:** recall@k, MRR/nDCG, context precision.
- **Generation:** faithfulness/groundedness, answer relevance, correctness against a reference.
- **Agents:** task success, trajectory and tool-call accuracy, steps and cost per task.
- **System:** P95 latency, cost per request, refusal and escalation rates.
- Prefer deterministic graders (exact match, schema checks, set overlap, executable checks)
  wherever the answer allows; use LLM judges only for what they can't cover.
- Golden set from real traffic plus synthetic cases for edges; start small (tens to low
  hundreds of labeled cases per critical slice), grow it from production failures, slice by
  segment, keep a holdout that is not tuned against.
- Version datasets; a dataset change is itself a change (§4).

## 10. Evaluator calibration

- Do not trust a judge automatically. Calibrate against human labels on a sample and report
  agreement before using its scores for decisions.
- Watch position, verbosity and self-preference bias; prefer pairwise comparison for A/B;
  pin the judge model and prompt version.
- Re-calibrate when the judge's model, prompt or rubric changes, or when the distribution of
  outputs shifts substantially.
- Low agreement means the rubric is ambiguous or the judge is wrong — fix that before scaling
  the evaluation.

## 11. Evidence storage and reuse

- Preserve enough evidence to reproduce failures, compare configurations and explain
  qualification decisions: configuration fingerprint (model, prompt version, parameters, tool
  schemas, retrieval config, dataset version, grader version), inputs, outputs, scores.
- Reuse is a fingerprint comparison: evidence is reusable for a capability when the parts of the
  fingerprint that capability depends on are unchanged.
- Apply privacy controls, redaction, retention requirements and access restrictions to
  evaluation traces; they often contain production data.

## 12. Production feedback loop

- Offline evaluation only covers what you thought of. Collect explicit and implicit feedback,
  score sampled production traces, and monitor input and retrieval drift.
- Every escaped regression becomes a dataset case and, where possible, a lower-layer test.
- Scheduled live runs on unchanged code detect provider-side drift; treat a provider model
  update as a model change (§4).

## 13. Evaluation stack

Start with what the team already has — the test runner (pytest, Vitest) plus the existing
tracing or observability platform often covers layers 1–4. Add tools only for a confirmed gap:
- Eval frameworks (Ragas, DeepEval, Promptfoo) — when metric implementations, dataset
  management or CI reporting would otherwise be hand-built.
- Tracing/eval platforms (Langfuse, Arize Phoenix, LangSmith, Braintrust, W&B Weave) — when
  traces, regression tracking and production monitoring need one place.
- OpenTelemetry + OpenInference — prefer over proprietary tracing when choosing fresh.
Verify current capabilities before recommending a specific tool.

## 14. Anti-patterns

- Live evals on every commit regardless of what changed.
- Proving permissions, state rules or schemas with an LLM call.
- Re-running the full suite to "be safe" when only a grader changed.
- Retrying failed runs until they pass; averaging away a critical failure.
- Comparing a candidate to a baseline number from a different dataset or grader version.
- An uncalibrated LLM judge as the sole release gate.
- Business rules embedded in prompts, so only live evaluation can check them (move them into
  code — a Verifiability fix).
- One giant end-to-end eval as the only signal, so no failure can be attributed.
- Eval infrastructure larger than the product needs.
