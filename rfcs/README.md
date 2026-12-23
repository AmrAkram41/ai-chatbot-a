# Project RFCs

This directory records significant architectural, API, and data-model decisions for `ai-chatbot-api`. These are internal project design records (not formal IETF standards).

## Naming and status conventions

- Filenames follow `RFC-NNN-short-slug.md` (zero-padded sequential number).
- Valid statuses:
  - `Proposed` — under discussion, not yet implemented.
  - `Accepted` — implemented and active in the codebase.
  - `Superseded` — replaced by a newer RFC (link to the replacement).

## Required sections

Every RFC includes:
1. Title, Status, and Date
2. Context / Problem
3. Goals and Non-Goals
4. Decision
5. Alternatives Considered
6. Consequences / Trade-offs

## Index

| RFC | Title | Status | Date |
| --- | --- | --- | --- |
| [RFC-001](RFC-001-architecture.md) | Layered Architecture and Pluggable AI Provider | Accepted | 2026-12-22 |
| [RFC-002](RFC-002-api-design.md) | REST API Contract, Versioning, and Error Envelope | Accepted | 2026-12-22 |
| [RFC-003](RFC-003-data-model.md) | Conversation and Message Data Model | Accepted | 2026-12-22 |
