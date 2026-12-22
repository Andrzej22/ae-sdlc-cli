# Models, Serving and Cost

Reference content is decision input: starting points and the conditions that flip them, not
mandates. Prices, limits and model line-ups change monthly — verify before quoting.

## Model selection

- Route by task: frontier models for hard reasoning, small/fast models for classification,
  extraction and routing.
- Cascades (cheap first, escalate on low confidence) often beat a single model on cost at equal
  quality — at the price of an extra component to evaluate.
- Every model or version change, including a provider-side update, is a model-facing change
  that needs live evidence for the affected capabilities.

## API vs self-hosted

- Self-host open-weight models when data residency, sustained volume or a latency floor justify
  the ops cost (GPUs, autoscaling, upgrades, on-call).
- Production serving: vLLM, SGLang, TGI (continuous batching, prefix caching, quantization).
  Ollama / llama.cpp are for local development and single-user setups, not multi-tenant
  production.
- Quantization changes model behavior: treat it as a model change for evaluation purposes.

## Latency anatomy

- TTFT (time to first token) vs TPOT (time per output token). Streaming improves perceived
  latency, not total. Output length usually dominates — cap it.
- Agent latency multiplies: tool round-trips × steps.

## Cost levers

- Prompt/prefix caching with a cache-friendly order (stable system prompt and tool definitions
  first, volatile content last).
- Batch APIs for offline work, including large evaluation runs.
- Semantic caching (with staleness and wrong-hit risk — a cache hit is an unverified answer).
- Model routing; parallel tool calls; output caps.
- Evaluation is part of cost: count live-eval inference per change and per release.

## Structured outputs

- Native schema enforcement / constrained decoding over parse-and-retry where available.
- It guarantees shape, not truth — still validate semantics in code. Schema validity is then a
  deterministic property and needs no live evaluation.

## Adaptation ladder

prompting → RAG → examples/few-shot → fine-tuning (format, style, narrow tasks, shorter prompts,
latency) → distillation into a small model (when volume justifies it; needs an eval set and
teacher data).

- Fine-tuning is a poor way to add fresh knowledge — that's RAG's job.
- Each rung up raises Changeability cost: a fine-tuned or distilled model must be retrained and
  requalified when the base model, data or task changes.

## Back-of-envelope

- Cost/day ≈ RPS × 86 400 × (input tokens × input price + output tokens × output price);
  discount cached input.
- Latency ≈ retrieval + rerank + TTFT + output tokens × TPOT (+ tool round-trips × steps).
- Evaluation cost per change ≈ cases × trials × configurations (baseline + candidate) × cost per
  case (including judge calls).
