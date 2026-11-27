---
doc_id: KN-025
title: Document version precedence
domain: Platform
status: active
effective_date: 2026-10-28
acl: internal
---

# Document version precedence

Effective document resolution: filter by authorized ACL; choose status=active with effective_date <= query_reference_date; if multiple eligible versions conflict, prefer the explicit supersedes chain and escalate if the chain is unclear. A file modified most recently is not necessarily effective. Future-effective drafts never override active policy before their start date.
