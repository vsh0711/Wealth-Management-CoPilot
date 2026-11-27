---
doc_id: KN-002
title: Plan and portfolio fields
domain: Wealth
status: active
effective_date: 2026-10-01
acl: internal
---

# Plan and portfolio fields

A goal plan has plan_id, client_id, goal_id, horizon_months, base_goal_cost_inr, assumed_inflation, expected_return, current_corpus_inr and last_updated_utc. A contribution ledger stores event_id, plan_id, amount_inr, status and occurred_at_utc. Do not double-count failed/reversed events. Reference portfolio MP-CONS: model equity share 20%, debt 70%, gold 10%, risk_profile conservative. MP-BAL: equity 55%, debt 35%, gold 10%, risk_profile moderate. Portfolio references do not override suitability review. Display client data only to authorized scopes.
