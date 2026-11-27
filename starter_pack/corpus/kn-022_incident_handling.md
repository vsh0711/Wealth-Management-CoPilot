---
doc_id: KN-022
title: Incident handling
domain: Platform
status: active
effective_date: 2026-10-14
acl: internal
---

# Incident handling

Incident severity S1 requires acknowledgment in 10 minutes; S2 in 30 minutes; S3 in 2 hours. Times are synthetic. Evidence sources: incident timeline logs, application traces, approved runbook, and API errors. Incident drafts require fields incident_id, severity, summary, evidence_ids, root_cause_status and approval_state. Draft status must be 'pending_approval'.
