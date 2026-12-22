# Retrieval Engineering

Reference content is decision input: starting points and the conditions that flip them, not
mandates. Verify vendor capabilities before citing them as current.

## Ingestion and parsing

- Layout-aware parsing for PDFs, tables and scans (OCR) is often the real quality ceiling —
  garbage chunks cap recall no matter the vector store. Inspect parsed output before tuning
  retrieval.
- Keep source metadata (document id, section, version, permissions, timestamps) attached to
  every chunk; filtering, citation and deletion all depend on it.

## Chunking

- Fixed-size with overlap as the baseline.
- Structure-aware (headings, sections, table boundaries).
- Parent-child / small-to-big: retrieve small chunks, feed the parent section.
- Contextual enrichment: prepend document-level context to each chunk before embedding.
- Choose by measured recall on the user's queries, not by default.

## Embeddings

- Pick on the user's own data — public leaderboards are a prior, not a verdict.
- Weigh dimension (storage, latency), multilingual needs, truncatable (Matryoshka) embeddings.
- A model change means re-embedding everything: plan a dual-index migration and compare recall
  before cutover. This is a large Changeability cost — factor it in when choosing.

## Freshness and deletion

- Incremental indexing; deletions that actually propagate to the index (GDPR, revoked
  documents).
- Ask: *"How long between a document changing and the answer changing?"*

## Permissions

- Enforce ACLs as a filter inside the retrieval query, never by asking the LLM to ignore what
  it was given. Permission filtering is deterministic and testable without a model.
- Sync permission changes into the index; choose tenant isolation (separate index/namespace vs
  row-level filter) by blast radius.
- Permission leaks via retrieval are among the most common enterprise RAG failures.

## Vector stores

- **pgvector / pgvectorscale** — a common starting point for most workloads (roughly under
  10–50M vectors): one database, SQL joins, transactional consistency between documents and
  embeddings. Flips on a measured limit: QPS ceiling, ANN latency floor, isolation needs.
- **Qdrant** — native sparse (SPLADE, miniCOIL) and ColBERT-style multi-vector late
  interaction; generous free tier.
- **Pinecone** — zero-ops managed scale, built-in inference (embeddings and reranking), BYOC.
- **Weaviate** — first-class hybrid search (vector + BM25 + filters); larger operational
  surface (the sharding model needs real attention).
- **Milvus / Zilliz Cloud, Vespa** — billion-scale tiers.

## Hybrid retrieval and reranking

- Dense + sparse (BM25/SPLADE) fused with Reciprocal Rank Fusion; reported gains on
  knowledge-heavy corpora are often in the high single to low double digits of recall — a prior
  to measure, not a promise.
- Cross-encoder rerankers (Cohere, BGE, Jina) as a precision stage; justify the added latency
  with measured gains.

## Verifying retrieval

- Retrieval has its own metrics (recall@k, MRR/nDCG, context precision) on a labeled query set;
  measure retrieval before judging generated answers, so failures can be attributed.
- Chunking, embedding or index changes invalidate retrieval evidence and possibly downstream
  answer quality — see the change → evidence matrix in `evaluation-engineering.md`.
