---
doc_id: KN-020
title: Database failover v3
domain: Platform
status: active
effective_date: 2026-11-05
acl: restricted
---

# Database failover v3

Operational database failover order: pause writers, verify replica replay position, switch read/write endpoint to healthy standby, run write-path smoke test, resume workers, monitor lag. Require incident commander approval for an actual failover. The assignment uses a dry-run validator only. Supersedes KN-021.
