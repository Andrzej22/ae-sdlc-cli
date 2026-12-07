# Artifact Store

Conversation memory is temporary. Durable accepted product state lives under `docs/product/`.

## Standalone work by default

For one coherent implementation unit, prepare a standalone spec. Use a new epic only for genuinely separable work (at least two specs). Existing local single-spec epics may still be read; do not create a hierarchy just to satisfy a template.

## Multiple implementation units

Illustrative local layout; the work publish command allocates IDs and writes the canonical artifacts:

```text
docs/product/epics/EPIC-001-feature/
├── epic.md
└── specs/
    ├── SPEC-001-a.md
    └── SPEC-002-b.md
```

## Standalone work

```text
docs/product/standalone/SPEC-010-short-title.md
```

## States

```text
DRAFT
READY
IN_PROGRESS
DONE
BLOCKED
```

`spec` is the executable artifact type. Dependencies reference other spec IDs. `REVIEW` is available only on a remote backend with a configured review mapping.

Local frontmatter supports JSON-style inline arrays, not arbitrary YAML. See [Configuration](CONFIGURATION.md) for dependency gates and evidence declarations. The local runtime scans `docs/product/`; editing artifact-store.json does not relocate it. For Linear and Jira see [Work backends](WORK_BACKENDS.md).
