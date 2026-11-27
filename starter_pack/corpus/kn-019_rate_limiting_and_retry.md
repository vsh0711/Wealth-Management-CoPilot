---
doc_id: KN-019
title: Rate limiting and retry
domain: Platform
status: active
effective_date: 2026-10-12
acl: internal
---

# Rate limiting and retry

ERR-429 indicates provider rate limiting. Honor Retry-After when present; otherwise bounded exponential backoff with random jitter. At most two retries, capped per-request wait budget 3 seconds for demo. Reuse idempotency keys; never blindly repeat a non-idempotent commit. After failure, return a partial or unavailable status and trace reason.
