---
doc_id: KN-027
title: Event stream contract
domain: Platform
status: active
effective_date: 2026-09-28
acl: internal
---

# Event stream contract

Each NDJSON event has event_id, entity_id, occurred_at_utc, event_type, payload, trace_id and source_version. Skip or quarantine malformed records with line number, not silent data loss. Stable sort by event-time then event-id for a deterministic replay; dedupe event_id for idempotent processing. Data can arrive out of order.
