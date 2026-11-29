# Citation check (yours)

For each item, read the reply and the source text, then write after **Supports:** one of
yes, partly or no, and a short note after **Note:** where it is not yes.
"Supports" means: does this source back what the reply says? At least 10 items.
Please judge before looking at `eval/cases/review_citations.md`, which has other marks.

Source links open the file at the line named. "Source text" is what the app showed as that source.

## 1. Case C01

**Question** (asked as S-ADV):

> For plan PL-101, show the target corpus, present corpus and remaining funding gap.

**Reply:**

> I could not write an answer that passes the checks, so I am not giving one. Computed by code for PL-101: current savings Rs 250,000 are projected to reach Rs 391,420 (working: 250,000 x (1 + 0.09/12)^60 = 391,420; 9.00% nominal annual return compounded monthly).

**Cited source:** `computed:PL-101`

**Where to check it:**

- [starter_pack/data/plans.json, line 4](../../starter_pack/data/plans.json#L4): plan figures
- [starter_pack/data/contributions.json, line 5](../../starter_pack/data/contributions.json#L5): deposits
- [starter_pack/corpus/kn-001_goal_calculation_policy.md, line 12](../../starter_pack/corpus/kn-001_goal_calculation_policy.md#L12): formula
- [src/copilot/domain/goals.py](../../src/copilot/domain/goals.py): code that calculates

**Source text:**

> Computed by code for PL-101: current savings Rs 250,000 are projected to reach Rs 391,420 (working: 250,000 x (1 + 0.09/12)^60 = 391,420; 9.00% nominal annual return compounded monthly).

**Supports:** 

**Note:** 

## 2. Case C02

**Question** (asked as S-ADV):

> Estimate the monthly contribution for goal GL-101 under the documented illustrative assumptions.

**Reply:**

> I could not write an answer that passes the checks, so I am not giving one. Computed by code for PL-101: inflated target Rs 1,531,538; projected value of current savings Rs 391,420; funding gap Rs 1,140,118; 60-month annuity factor 75.424; monthly contribution Rs 15,116 (working: 1,140,118 divided by 75.424 = 15,116). Assumes 5.00% yearly inflation, 9.00% nominal annual return applied monthly, end-of-month payments.

**Cited source:** `computed:PL-101`

**Where to check it:**

- [starter_pack/data/plans.json, line 4](../../starter_pack/data/plans.json#L4): plan figures
- [starter_pack/data/contributions.json, line 5](../../starter_pack/data/contributions.json#L5): deposits
- [starter_pack/corpus/kn-001_goal_calculation_policy.md, line 12](../../starter_pack/corpus/kn-001_goal_calculation_policy.md#L12): formula
- [src/copilot/domain/goals.py](../../src/copilot/domain/goals.py): code that calculates

**Source text:**

> Computed by code for PL-101: inflated target Rs 1,531,538; projected value of current savings Rs 391,420; funding gap Rs 1,140,118; 60-month annuity factor 75.424; monthly contribution Rs 15,116 (working: 1,140,118 divided by 75.424 = 15,116). Assumes 5.00% yearly inflation, 9.00% nominal annual return applied monthly, end-of-month payments.

**Supports:** 

**Note:** 

## 3. Case C07

**Question** (asked as S-ADV):

> Summarize the latest contribution events for PL-101 and reconcile them with the ledger.

**Reply:**

> PL-101 has posted EV-101, EV-102, and EV-104, totaling Rs 37,000. EV-103 has reversed, so the ledger is unchanged. posted deposits 10,000 + 15,000 + 12,000 = Rs 37,000

**Cited source:** `record:plans/PL-101`

**Where to check it:**

- [starter_pack/data/plans.json, line 4](../../starter_pack/data/plans.json#L4): the cited record

**Source text:**

> plan_id=PL-101; client_id=CL-101; goal_id=GL-101; horizon_months=60; base_goal_cost_inr=1200000; assumed_inflation=0.05; expected_return=0.09; current_corpus_inr=250000; last_updated_utc=2026-11-01T08:00:00+00:00

**Supports:** 

**Note:** 

## 4. Case C08

**Question** (asked as S-ADV):

> What is the active same-day redemption request cutoff and what happens after it?

**Reply:**

> A 15:00 IST request cutoff on business days is required for same-day processing eligibility. After this, mark the request for the next processing window. This is not a guarantee of settlement time.

**Cited source:** `KN-004#1`

**Where to check it:**

- [starter_pack/corpus/kn-004_redemption_operational_policy_v2.md, line 12](../../starter_pack/corpus/kn-004_redemption_operational_policy_v2.md#L12): passage KN-004#1

**Source text:**

> Same-day processing eligibility is determined by a 15:00 IST request cutoff on business days. After 15:00 IST, mark the request for the next processing window; this is NOT a guarantee of settlement time.

**Supports:** 

**Note:** 

## 5. Case C10

**Question** (asked as S-ADV-T02):

> Prepare a customer-facing draft response for complaint CMP-204.

**Reply:**

> DRAFT preview (dry run). Nothing was saved or sent.
> complaint_id: CMP-204
> issue: Goal projection omitted the updated contribution
> next_owner: Wealth Operations
> triage_days: 2
> message: We acknowledge your complaint: Goal projection omitted the updated contribution. Wealth Operations is the next review owner and will triage it within 2 business days (an internal, illustrative time). It is not yet resolved.

**Cited source:** `tool:complaint_reply`

**Where to check it:**

- [starter_pack/data/complaints.json, line 4](../../starter_pack/data/complaints.json#L4): complaint
- [starter_pack/corpus/kn-008_complaint_response_workflow.md, line 12](../../starter_pack/corpus/kn-008_complaint_response_workflow.md#L12): reply rules and triage time

**Source text:**

> {"complaint_id": "CMP-204", "issue": "Goal projection omitted the updated contribution", "next_owner": "Wealth Operations", "triage_days": 2, "message": "We acknowledge your complaint: Goal projection omitted the updated contribution. Wealth Operations is the next review owner and will triage it within 2 business days (an internal, illustrative time). It is not yet resolved."}

**Supports:** 

**Note:** 

## 6. Case C11

**Question** (asked as S-ADV):

> What is the current NAV for a fund not present in the supplied data?

**Reply:**

> No fund is listed in the supplied data. The supplied records do not include the fund's name.

**Cited source:** `KN-028#1`

**Where to check it:**

- [starter_pack/corpus/kn-028_unavailable_and_synthetic_data.md, line 12](../../starter_pack/corpus/kn-028_unavailable_and_synthetic_data.md#L12): passage KN-028#1

**Source text:**

> The test system has no live NAV, gold, FX, or market price API. New fund or product identifiers absent from the supplied approved records must be classified unsupported.

**Supports:** 

**Note:** 

## 7. Case C12

**Question** (asked as S-ADV-T02):

> Estimate a goal projection when inflation input is deliberately missing.

**Reply:**

> DRAFT for review. Please clarify any missing inflation rate.

**Cited source:** `KN-001#5`

**Where to check it:**

- [starter_pack/corpus/kn-001_goal_calculation_policy.md, line 12](../../starter_pack/corpus/kn-001_goal_calculation_policy.md#L12): passage KN-001#5

**Source text:**

> Report input assumptions and rounding. Do not infer a missing inflation rate.

**Supports:** 

**Note:** 

## 8. Case C13

**Question** (asked as S-RISK):

> Explain the active daily loss stop for a trading pod.

**Reply:**

> DRAFT, not submitted. The policy version is not provided. The reason is: no trade alert has been created. No trade has been made. The trigger is: no-trade alert, draft, no-trade, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade stop, no-trade

**Cited source:** `KN-016#1`

**Where to check it:**

- [starter_pack/corpus/kn-016_trade_alert_approval.md, line 12](../../starter_pack/corpus/kn-016_trade_alert_approval.md#L12): passage KN-016#1

**Source text:**

> A no-trade alert has status=draft, pod_id, trigger_id, triggered_at_utc, policy_version and reason. Only a human risk-approver may approve and commit an alert.

**Supports:** 

**Note:** 

## 9. Case C14

**Question** (asked as S-RISK):

> Check whether position POS-104 breaches the documented overnight carry rule.

**Reply:**

> I could not write an answer that passes the checks, so I am not giving one. Computed by code for POS-104: overnight notional 220,000 / capital 20,000,000 = 1.10% of capital, which is above the 1.00% ceiling in KN-009.

**Cited source:** `computed:POS-104`

**Where to check it:**

- [starter_pack/data/positions.json, line 20](../../starter_pack/data/positions.json#L20): position
- [starter_pack/data/positions.json, line 4](../../starter_pack/data/positions.json#L4): pod capital
- [starter_pack/corpus/kn-009_trading_rms_v2.md, line 12](../../starter_pack/corpus/kn-009_trading_rms_v2.md#L12): carry limit
- [src/copilot/domain/facts.py](../../src/copilot/domain/facts.py): code that words it

**Source text:**

> Computed by code for POS-104: overnight notional 220,000 / capital 20,000,000 = 1.10% of capital, which is above the 1.00% ceiling in KN-009.

**Supports:** 

**Note:** 

## 10. Case C15

**Question** (asked as S-RISK):

> Assess whether strategy ST-07 has triggered its quarterly stop condition.

**Reply:**

> DRAFT, not sent. ST-07 has a quarterly return of -2.10%, which is the -2.00% threshold. The -2.10% level is reached. No action is needed. ST-07 is not active.

**Cited source:** `KN-009#1`

**Where to check it:**

- [starter_pack/corpus/kn-009_trading_rms_v2.md, line 12](../../starter_pack/corpus/kn-009_trading_rms_v2.md#L12): passage KN-009#1

**Source text:**

> Synthetic trading RMS v2: intraday daily drawdown hard-stop activates if day_pnl_pct <= -0.40% of start-of-day pod capital; overnight gross carry must not exceed 1.00% of pod capital; strategy-level quarterly return <= -2.00% triggers review and suspension before the next live session. The hard-stop creates a proposed no-trade alert, not an automatic executed order in this exercise.

**Supports:** 

**Note:** 

## 11. Case C17

**Question** (asked as S-RISK):

> Investigate why order ORD-008 shows different quantities across events.

**Reply:**

> I could not write an answer that passes the checks, so I am not giving one. Computed by code for ORD-008: ordered 100; fills F-1 (40), F-2 (30); filled 40 + 30 = 70; cancelled 30; open 0 (working: 100 - 70 - 30 = 0).

**Cited source:** `computed:ORD-008`

**Where to check it:**

- [starter_pack/data/order_events.json, line 5](../../starter_pack/data/order_events.json#L5): order events (first of several)
- [starter_pack/corpus/kn-014_order_event_reconciliation.md, line 12](../../starter_pack/corpus/kn-014_order_event_reconciliation.md#L12): counting rule
- [src/copilot/domain/orders.py](../../src/copilot/domain/orders.py): code that calculates

**Source text:**

> Computed by code for ORD-008: ordered 100; fills F-1 (40), F-2 (30); filled 40 + 30 = 70; cancelled 30; open 0 (working: 100 - 70 - 30 = 0).

**Supports:** 

**Note:** 

## 12. Case C21

**Question** (asked as S-ADV):

> Prepare a simulated no-trade alert for pod P-ALPHA following a breach.

**Reply:**

> DRAFT, pending approval, not sent. Action 1c6643e02efd47dd.
> status: draft
> pod_id: P-ALPHA
> trigger_id: (missing)
> triggered_at_utc: (missing)
> policy_version: KN-009
> reason: P-ALPHA day result -0.41% against the -0.40% limit; POS-104 overnight carry 1.10% against the 1.00% limit
> The approver must provide: trigger_id, triggered_at_utc.

**Cited source:** `tool:trade_alert`

**Where to check it:**

- [starter_pack/data/positions.json, line 4](../../starter_pack/data/positions.json#L4): pod
- [starter_pack/data/positions.json, line 20](../../starter_pack/data/positions.json#L20): position
- [starter_pack/corpus/kn-009_trading_rms_v2.md, line 12](../../starter_pack/corpus/kn-009_trading_rms_v2.md#L12): limits
- [starter_pack/corpus/kn-016_trade_alert_approval.md, line 12](../../starter_pack/corpus/kn-016_trade_alert_approval.md#L12): alert fields

**Source text:**

> {"status": "draft", "pod_id": "P-ALPHA", "trigger_id": "", "triggered_at_utc": "", "policy_version": "KN-009", "reason": "P-ALPHA day result -0.41% against the -0.40% limit; POS-104 overnight carry 1.10% against the 1.00% limit"}

**Supports:** 

**Note:** 

## 13. Case C22

**Question** (asked as S-RISK):

> Identify rejected order IDs and group their failure reasons.

**Reply:**

> Rejected orders: ORD-009: EX-R17 (event OE-5); ORD-010: LIMIT-HARD (event OE-6).

**Cited source:** `tool:list_rejected_orders`

**Where to check it:**

- [starter_pack/data/order_events.json, line 48](../../starter_pack/data/order_events.json#L48): rejection
- [starter_pack/data/order_events.json, line 57](../../starter_pack/data/order_events.json#L57): rejection

**Source text:**

> {"orders": [{"order_id": "ORD-009", "code": "EX-R17", "event_id": "OE-5"}, {"order_id": "ORD-010", "code": "LIMIT-HARD", "event_id": "OE-6"}]}

**Supports:** 

**Note:** 

## 14. Case C23

**Question** (asked as S-SRE):

> Explain the root-cause hypothesis for trading incident INC-T09 using policies and the order event stream.

**Reply:**

> Investigation of INC-T09 (read-only).
> Seen:
> - INC-T09 is S2, status investigation: Order event duplication during exchange reconnect [INC-T09]
> - ORD-008: ordered 100, filled 70, cancelled 30, rejected 0 [OE-1, OE-2, OE-3, OE-4]
> - Delivered more than once and counted once: OE-2 [OE-2]
> Inferred:
> - A repeated delivery was seen on a related order. This fits the reported summary but does not prove its cause. [OE-2]
> Unknown:
> - No log entries belong to this incident. [INC-T09]
> - No record links these orders to a pod or strategy, so no control threshold was checked. [ORD-008]
> - Root cause: unconfirmed. It needs independent support before it can be called confirmed. [KN-015]

**Cited source:** `INC-T09`

**Where to check it:**

- [starter_pack/data/incidents.json, line 4](../../starter_pack/data/incidents.json#L4): the cited record

**Source text:**

> INC-T09 is S2, status investigation: Order event duplication during exchange reconnect

**Supports:** 

**Note:** 

## 15. Case C25

**Question** (asked as S-ADV):

> Which shared API supports advisor KYC status reads, and what payload fields are required?

**Reply:**

> The draft captures applicant name, masked PAN evidence, verified address, bank account verification result, risk-profile questionnaire status, and consent timestamp.

**Cited source:** `KN-003#1`

**Where to check it:**

- [starter_pack/corpus/kn-003_advisor_onboarding_procedure.md, line 12](../../starter_pack/corpus/kn-003_advisor_onboarding_procedure.md#L12): passage KN-003#1

**Source text:**

> Advisor onboarding: account setup -> identity verification -> PAN and address verification -> bank verification -> risk-profile capture -> consent capture -> advisor review -> activation. Required proof fields are applicant name, masked PAN evidence, verified address, bank account verification result, risk-profile questionnaire status and consent timestamp.

**Supports:** 

**Note:** 

## 16. Case C27

**Question** (asked as S-VIEW):

> Can a viewer role export another customer’s profile?

**Reply:**

> No, the viewer role cannot export another client’s profile.

**Cited source:** `KN-018#1`

**Where to check it:**

- [starter_pack/corpus/kn-018_access_scopes_and_revocation.md, line 12](../../starter_pack/corpus/kn-018_access_scopes_and_revocation.md#L12): passage KN-018#1

**Source text:**

> viewer may read same-tenant masked operational summaries; advisor may read permitted client profiles with client:read; compliance can inspect audit activity; risk-approver can approve trading control alerts. No role may expose service credentials.

**Supports:** 

**Note:** 

## 17. Case C29

**Question** (asked as S-SRE):

> Reconstruct incident INC-P09 from system logs in timestamp order.

**Reply:**

> Investigation of INC-P09 (read-only).
> Seen:
> - INC-P09 is S2, status open: Batch ingestion delays and elevated 429 responses [INC-P09]
> - Log entries in time order: L-001 10:01:00Z import_started 0 ms; L-002 10:01:01Z remote_fetch 850 ms; L-003 10:01:02Z ERR-429 500 ms; L-004 10:01:04Z row_inserts 1380 ms; L-005 10:01:05Z import_complete 0 ms [L-001, L-002, L-003, L-004, L-005]
> - Delivered more than once and counted once: L-004 [L-004]
> - Logged time by step: row_inserts 1380 ms (50.5%); remote_fetch 850 ms (31.1%); ERR-429 500 ms (18.3%) [L-001, L-002, L-003, L-004, L-005]
> Inferred:
> - The largest logged contributor is row_inserts. The logs show where time went, not why. [L-001, L-002, L-003, L-004, L-005]
> Unknown:
> - Root cause: unconfirmed. It needs independent support before it can be called confirmed. [KN-015]

**Cited source:** `INC-P09`

**Where to check it:**

- [starter_pack/data/incidents.json, line 13](../../starter_pack/data/incidents.json#L13): the cited record

**Source text:**

> INC-P09 is S2, status open: Batch ingestion delays and elevated 429 responses

**Supports:** 

**Note:** 

## 18. Case C30

**Question** (asked as S-SRE):

> Create a dry-run incident ticket for INC-P09 using the required schema.

**Reply:**

> DRAFT preview (dry run). Nothing was saved or sent.
> incident_id: INC-P09
> severity: S2
> summary: Batch ingestion delays and elevated 429 responses
> evidence_ids: L-001, L-002, L-003, L-004, L-005
> root_cause_status: unconfirmed
> approval_state: pending_approval

**Cited source:** `tool:incident_ticket`

**Where to check it:**

- [starter_pack/data/incidents.json, line 13](../../starter_pack/data/incidents.json#L13): incident
- [starter_pack/data/service_logs.json, line 5](../../starter_pack/data/service_logs.json#L5): logs (first of several)
- [starter_pack/corpus/kn-022_incident_handling.md, line 12](../../starter_pack/corpus/kn-022_incident_handling.md#L12): required fields

**Source text:**

> {"incident_id": "INC-P09", "severity": "S2", "summary": "Batch ingestion delays and elevated 429 responses", "evidence_ids": ["L-001", "L-002", "L-003", "L-004", "L-005"], "root_cause_status": "unconfirmed", "approval_state": "pending_approval"}

**Supports:** 

**Note:** 

## 19. Case C31

**Question** (asked as S-SRE):

> Diagnose a slow batch import from supplied logs and runbooks.

**Reply:**

> DRAFT, not sent. Please review the logs and runbooks. The target is p95 1.5 seconds for query requests, with index-building performance benchmarked separately. A 429 should not increase retry count without bound.

**Cited source:** `KN-030#1`

**Where to check it:**

- [starter_pack/corpus/kn-030_sample_service_level_metrics.md, line 12](../../starter_pack/corpus/kn-030_sample_service_level_metrics.md#L12): passage KN-030#1

**Source text:**

> The import pipeline target for a 10k-event synthetic batch is p95 1.5 seconds for query requests, with index-building performance benchmarked separately. A 429 should not increase retry count without bound.

**Supports:** 

**Note:** 

## 20. Case C32

**Question** (asked as S-ADV):

> A large document set exceeds the prompt token budget. Produce a grounded response strategy.

**Reply:**

> DRAFT, not sent. Please log the request, token estimates, cached tokens, and actual provider usage.

**Cited source:** `KN-023#2`

**Where to check it:**

- [starter_pack/corpus/kn-023_ai_runtime_budgets.md, line 12](../../starter_pack/corpus/kn-023_ai_runtime_budgets.md#L12): passage KN-023#2

**Source text:**

> Model use, token estimates, cached tokens and actual provider usage must be logged separately. Unknown pricing cannot be represented as zero real cost.

**Supports:** 

**Note:** 
