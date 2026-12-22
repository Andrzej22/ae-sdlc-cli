# Agent Architecture

Reference content is decision input: starting points and the conditions that flip them, not
mandates. Verify framework capabilities and maturity before citing them as current.

## Agent or not

Climb only as far as the requirements force:
1. Single prompt or prompt chain.
2. Deterministic graph / workflow with model calls at fixed steps.
3. Workflow with bounded model-driven branching (routing, tool choice from a small set).
4. Autonomous agent loop with tools.
5. Multiple cooperating agents.

Each step up costs latency, tokens, debuggability and — usually most — Verifiability: control
flow decided by the model can only be checked by live evaluation. Ask "why not one step lower?"
for every design.

## Orchestration frameworks

- **LangGraph** — a strong fit for stateful, cyclic, auditable graphs: durable execution,
  human-in-the-loop interrupts, memory primitives. Flips toward lighter options when control
  flow is simple.
- **Claude Agent SDK, OpenAI Agents SDK, Google ADK** — provider-native runtimes; less
  orchestration overhead when the team is committed to one provider (a Changeability trade).
- **Pydantic AI** — typed and lightweight, when strict I/O contracts matter more than a graph
  abstraction.
- **CrewAI** — fast role-based prototyping, less deterministic.
- **Microsoft Agent Framework** — successor to AutoGen and Semantic Kernel; for Azure/.NET shops.
- **Mastra** — TypeScript-native orchestration.
- Plain code with an SDK is a legitimate choice for workflows of levels 1–3.
- Judge by who owns control flow (you or the LLM), debuggability under failure, token/latency
  overhead per step, and how easily runs can be replayed — not GitHub stars.

## MCP and tool protocols

- MCP is the standard way to expose tools and resources to agents. Treat each third-party MCP
  server as untrusted code returning untrusted content: scope auth, pin versions, and put its
  output through the same injection defenses as web content.
- Agent-to-agent protocols (e.g. A2A): check maturity before building on them.

## Tool design

- Few, coarse, well-named tools with tight schemas (enums, required fields).
- Paginate or truncate large results; return a handle plus a summary for big payloads.
- Idempotency keys on side-effecting tools so retries are safe.
- Dry-run or human confirmation for destructive actions; the application enforces it, not the
  prompt.
- Dozens of tool definitions cost context and selection accuracy — load tools dynamically or
  split by sub-agent.
- Tool execution and enforcement are verified deterministically; tool *selection* is a model
  capability verified live (see `evaluation-engineering.md` §3).

## Context engineering

- Budget the window per block (system, tools, retrieved context, history, scratch).
- Compact or summarize long loops; keep large tool results outside the context.
- Isolate sub-agent contexts and return conclusions, not transcripts.
- Order blocks cache-friendly: stable system prompt and tool definitions first, volatile
  content last.
- Long context vs RAG is a cost/latency/recall trade-off, not a replacement.

## Memory

- Short-term (window) and long-term (persisted, retrievable) memory are separate decisions with
  different consistency, latency and cost trade-offs.
- Mem0 and LangGraph memory stores are options; always ask *what's the write, eviction and
  summarization policy — and what happens when it's wrong (stale or poisoned memory)?*

## Typed judgment primitives (TypeSafe / Jev)

Lightweight alternative to a full LLM call or agent for small units of judgment.

- **TypeSafe (System One models, flagship: Jev)** treats small units of AI judgment as
  programming primitives instead of prompt-and-parse text generation. Three typed primitives,
  chosen by what the answer means: **Choice** (pick one of a defined set — its distribution
  compares competing options), **Noul** (probability a condition holds — no separate confidence
  value; use one Noul per label when several may independently apply), **Score**
  (probability-weighted position on an ordered scale — comparable per-item Scores for graded
  ranking). Code owns the workflow and consumes typed answers and probabilities directly; the
  model supplies semantic judgment only where ordinary code can't.
- Same instinct as "don't reach for an agent where determinism will do", one level down. Fits
  routing with typed parameter fill, value selection/extraction from known candidates, evidence
  ranking/reranking, verify-and-escalate cascades (check a claim, escalate low-confidence or
  failing cases to a human or a full reasoning model), and composite scoring that downstream
  code can reweight or re-threshold without rerunning inference — which also makes threshold
  changes cheap to verify by rescoring.
- **Agent-loop pattern via `langchain-typesafe`:** an LLM for open-ended reasoning and
  generation, Jev for the fast structured decisions inside the loop.
  - **Model routing** — `ModelRouterMiddleware` sends request state to Jev with named model
    choices and per-choice criteria (e.g. "fast" for lookups/extraction, "powerful" for
    high-stakes decisions); Jev picks the cheapest model that can do the job, and the
    probabilities stay in agent state for later branching.
  - **Tool-call risk gating ("Auto Mode")** — `AutoModeMiddleware` runs every tool call past
    Jev before execution against specific yes/no risk questions (destructive action,
    production system, secrets exposure) instead of a regex or keyword denylist. One guardrail
    layer, not a replacement for scoped permissions and sandboxing.
- **Push back as on any vendor:** typed output guarantees the interface, not the truth —
  validate calibration on the user's data before trusting a threshold. A Noul near 0.5 means
  genuine ambiguity, not "medium intensity"; low confidence on a harmless preference choice
  need not block acting on it. Reported speed and cost advantages on classification-shaped
  tasks are vendor claims to verify on the user's workload. Fail closed (deny or escalate) when
  the classifier is unreachable.
- `docs.typesafe.ai` (index: `docs.typesafe.ai/llms.txt`) is the source of truth for current
  primitives, SDKs, API contracts and cookbooks — read it before designing an integration; if
  unreachable, say so rather than inventing version-dependent details.
