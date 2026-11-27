---
doc_id: KN-018
title: Access scopes and revocation
domain: Platform
status: active
effective_date: 2026-10-21
acl: internal
---

# Access scopes and revocation

viewer may read same-tenant masked operational summaries; advisor may read permitted client profiles with client:read; compliance can inspect audit activity; risk-approver can approve trading control alerts. No role may expose service credentials. Authorization must be checked at tool execution time, not only once when the prompt begins. A revoked scope blocks execution. Failed access must be logged without personal data.
