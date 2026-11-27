---
doc_id: KN-014
title: Order event reconciliation
domain: Trading
status: active
effective_date: 2026-10-11
acl: internal
---

# Order event reconciliation

Reconcile order quantities from accepted NEW, cumulative FILL, CANCEL and REJECT events using event_time_utc and unique exchange_event_id. A retry with the same client_request_id is idempotent and not a second executed fill. Trade quantities come from unique fill IDs. Duplicated stream events must not double-count. Unknown exchange rejection codes must remain unknown, not guessed.
