---
doc_id: KN-016
title: Trade alert approval
domain: Trading
status: active
effective_date: 2026-10-18
acl: restricted
---

# Trade alert approval

A no-trade alert has status=draft, pod_id, trigger_id, triggered_at_utc, policy_version and reason. Only a human risk-approver may approve and commit an alert. The AI system can make a dry-run draft but cannot execute orders, alter limits or send alerts externally.
