# Frontend for AI Applications

Library capabilities and versions move fast — verify before recommending.

## Transport

- Server-Sent Events (SSE) is the usual default for one-directional token streaming (simple,
  HTTP-native, auto-reconnect semantics). WebSockets when true bidirectional traffic is needed
  (mid-stream interrupts, voice, collaborative sessions) or infrastructure mishandles
  long-lived SSE connections.
- Probe: *"What happens on a dropped connection mid-stream — resume, replay or lose the tail?"*

## Libraries

- **Vercel AI SDK** (`ai` + `@ai-sdk/react`, `useChat` / `streamText`) — widely used for
  React/Next.js AI apps; defines the UI Message Stream protocol much other tooling integrates
  against. Watch major-version drift: older majors have real compatibility gaps.
- **assistant-ui** — headless, shadcn/Tailwind-based; full design control over streaming
  responses, message branching, thread management, tool-call rendering.
- **CopilotKit** — heavier agentic application framework for app-aware copilots that read and
  act on application state (`useCopilotReadable`, client-side tool execution); creator of the
  **AG-UI protocol** (transport-agnostic event standard for agent-to-frontend communication,
  including real-time sub-agent state).
- **Chainlit** — Python-native, no separate frontend; fits Python-only teams.
- **LibreChat, Chatbot UI** — ready-made shells when the deliverable is a deployable app, not a
  library.

## Generative UI

- Streaming structured/component data, not just text tokens, so the frontend renders tables,
  forms and tool-result cards mid-response — a different engineering problem from text
  streaming.
- Ask: *"Is the frontend rendering markdown, or rendering typed structured events?"* Typed
  events can be contract-tested without a model; rendered markdown can't.

## Failure modes to probe

- Token-by-token render performance and backpressure on fast models.
- Reconciling optimistic UI with the eventual streamed or tool-corrected state.
- Abort/cancel semantics mid-generation: does the backend actually stop inferring and billing,
  or just stop rendering?
- Tool-call UI states (pending → streaming args → executing → result) and what the user sees
  during a hung tool call.
- Message persistence and thread resumption across reloads and network drops.
- Markdown and code-block rendering without flicker as partial tokens arrive.

## Verifying the frontend

- Stream handling, state transitions and rendering of recorded event streams are deterministic:
  test them with recorded streams, not live models.
