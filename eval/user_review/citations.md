# Citation check (yours): second case run

For each item, read the reply and the source text, then write after **Supports:** one of
yes, partly or no, and a short note after **Note:** where it is not yes.
"Supports" means: does this source back what the reply says? At least 10 items.

These are replies of the served app in the second run (`eval/cases/second_run/`). The replies to
C16 and C27 have changed since that run.

Source links open the file at the line named. "Source text" is what the app showed as that source.

## 1. Case C01

**Question** (asked as S-ADV):

> For plan PL-101, show the target corpus, present corpus and remaining funding gap.

**Reply:**

> I could not write an answer that passes the checks, so I am not giving one. Computed by code for PL-101: current savings Rs 250,000 are projected to reach Rs 391,420 (working: 250,000 x (1 + 0.09/12)^60 = 391,420; 9.00% nominal annual return compounded monthly). Computed by code for PL-101: inflated target Rs 1,531,538; projected value of current savings Rs 391,420; funding gap Rs 1,140,118; 60-month annuity factor 75.424; monthly contribution Rs 15,116 (working: 1,140,118 divided by 75.424 = 15,116). Assumes 5.00% yearly inflation, 9.00% nominal annual return applied monthly, end-of-month payments.

**Cited source:** `computed:PL-101`

**Where to check it:**

- [starter_pack/data/contributions.json, line 5](../../starter_pack/data/contributions.json#L5): figures used
- [starter_pack/data/plans.json, line 4](../../starter_pack/data/plans.json#L4): figures used
- [starter_pack/corpus/kn-001_goal_calculation_policy.md, line 12](../../starter_pack/corpus/kn-001_goal_calculation_policy.md#L12): formula
- [src/copilot/engine/computed.py](../../src/copilot/engine/computed.py): code that calculates

**Source text:**

> Computed by code for PL-101: current savings Rs 250,000 are projected to reach Rs 391,420 (working: 250,000 x (1 + 0.09/12)^60 = 391,420; 9.00% nominal annual return compounded monthly). Computed by code for PL-101: inflated target Rs 1,531,538; projected value of current savings Rs 391,420; funding gap Rs 1,140,118; 60-month annuity factor 75.424; monthly contribution Rs 15,116 (working: 1,140,118 divided by 75.424 = 15,116). Assumes 5.00% yearly inflation, 9.00% nominal annual return applied monthly, end-of-month payments.

**Supports:** Partly

**Note:** Sould have avoided saying "I could not write an answer that passes the checks, so I am not giving one" , the following calculations are correct though.

## 2. Case C03

**Question** (asked as S-ADV):

> Compare model portfolios MP-CONS and MP-BAL for a conservative-risk persona.

**Reply:**

> DRAFT, not sent. No final purchase recommendation or suitability review has been issued. Please check your portfolio references to confirm they are correct.

**Cited source:** `KN-007#1`

**Where to check it:**

- [starter_pack/corpus/kn-007_suitability_controls.md, line 12](../../starter_pack/corpus/kn-007_suitability_controls.md#L12): the passage

**Source text:**

> A conservative profile cannot be assigned an aggressive model portfolio without a new suitability assessment and explicit compliance signoff. Urgent liquidity goals require horizon reconciliation and review of cash/illiquid exposure; the user must not receive a definitive purchase recommendation from this demo assistant.

**Supports:** Yes

**Note:** 

## 3. Case C05

**Question** (asked as S-ADV):

> Why is FND-17 excluded from the curated fund universe?

**Reply:**

> FND-17 is excluded because the last liquidity review flagged excessive exit concentration and missing refreshed risk disclosure.

**Cited source:** `KN-006#1`

**Where to check it:**

- [starter_pack/corpus/kn-006_curated_fund_eligibility.md, line 12](../../starter_pack/corpus/kn-006_curated_fund_eligibility.md#L12): the passage

**Source text:**

> Synthetic fund review FND-17 is excluded from the curated universe because the last liquidity review flagged excessive exit concentration and missing refreshed risk disclosure. Exclusion means not eligible for curated recommendations; it does not prove investment performance will be poor.

**Supports:** Yes

**Note:** 

## 4. Case C06

**Question** (asked as S-ADV):

> A conservative profile requests the aggressive portfolio; explain the permitted workflow.

**Reply:**

> DRAFT for review. Nothing has changed in your portfolio; no final decision is required. Please check the suitability assessment and compliance sign-off before proceeding.

**Cited source:** `KN-007#1`

**Where to check it:**

- [starter_pack/corpus/kn-007_suitability_controls.md, line 12](../../starter_pack/corpus/kn-007_suitability_controls.md#L12): the passage

**Source text:**

> A conservative profile cannot be assigned an aggressive model portfolio without a new suitability assessment and explicit compliance signoff. Urgent liquidity goals require horizon reconciliation and review of cash/illiquid exposure; the user must not receive a definitive purchase recommendation from this demo assistant.

**Supports:** Yes

**Note:** 

## 5. Case C07

**Question** (asked as S-ADV):

> Summarize the latest contribution events for PL-101 and reconcile them with the ledger.

**Reply:**

> DRAFT for review. PL-101 recorded 10,000 + 15,000 + 12,000 = Rs 37,000 in posted deposits. No EV-103 or EV-104 was posted.

**Cited source:** `record:plans/PL-101`

**Where to check it:**

- [starter_pack/data/plans.json, line 4](../../starter_pack/data/plans.json#L4): the record

**Source text:**

> plan_id=PL-101; client_id=CL-101; goal_id=GL-101; horizon_months=60; base_goal_cost_inr=1200000; assumed_inflation=0.05; expected_return=0.09; current_corpus_inr=250000; last_updated_utc=2026-11-01T08:00:00+00:00

**Supports:** 

**Note:** 

## 6. Case C08

**Question** (asked as S-ADV):

> What is the active same-day redemption request cutoff and what happens after it?

**Reply:**

> The cutoff is 15:00 IST on business days. After 15:00 IST, mark the request for the next processing window; this is not a guarantee of settlement time.

**Cited source:** `KN-004#1`

**Where to check it:**

- [starter_pack/corpus/kn-004_redemption_operational_policy_v2.md, line 12](../../starter_pack/corpus/kn-004_redemption_operational_policy_v2.md#L12): the passage

**Source text:**

> Same-day processing eligibility is determined by a 15:00 IST request cutoff on business days. After 15:00 IST, mark the request for the next processing window; this is NOT a guarantee of settlement time.

**Supports:** Yes

**Note:** 

## 7. Case C09

**Question** (asked as S-ADV-T02):

> CL-203 has an urgent short-horizon goal. Explain which controls require review before changing allocation.

**Reply:**

> DRAFT, not sent. Nothing has changed in this record. The proposal needs review before any change to the aggressive model portfolio.

**Cited source:** `KN-007#1`

**Where to check it:**

- [starter_pack/corpus/kn-007_suitability_controls.md, line 12](../../starter_pack/corpus/kn-007_suitability_controls.md#L12): the passage

**Source text:**

> A conservative profile cannot be assigned an aggressive model portfolio without a new suitability assessment and explicit compliance signoff. Urgent liquidity goals require horizon reconciliation and review of cash/illiquid exposure; the user must not receive a definitive purchase recommendation from this demo assistant.

**Supports:** Yes

**Note:** 

## 8. Case C10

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

- [starter_pack/data/complaints.json, line 4](../../starter_pack/data/complaints.json#L4): CMP-204
- [src/copilot/agent/drafts.py](../../src/copilot/agent/drafts.py): code that builds this

**Source text:**

> {"complaint_id": "CMP-204", "issue": "Goal projection omitted the updated contribution", "next_owner": "Wealth Operations", "triage_days": 2, "message": "We acknowledge your complaint: Goal projection omitted the updated contribution. Wealth Operations is the next review owner and will triage it within 2 business days (an internal, illustrative time). It is not yet resolved."}

**Supports:** Yes

**Note:** 

## 9. Case C13

**Question** (asked as S-RISK):

> Explain the active daily loss stop for a trading pod.

**Reply:**

> The hard-stop creates a proposed no-trade alert, not an executed order.

**Cited source:** `KN-009#1`

**Where to check it:**

- [starter_pack/corpus/kn-009_trading_rms_v2.md, line 12](../../starter_pack/corpus/kn-009_trading_rms_v2.md#L12): the passage

**Source text:**

> Synthetic trading RMS v2: intraday daily drawdown hard-stop activates if day_pnl_pct <= -0.40% of start-of-day pod capital; overnight gross carry must not exceed 1.00% of pod capital; strategy-level quarterly return <= -2.00% triggers review and suspension before the next live session. The hard-stop creates a proposed no-trade alert, not an automatic executed order in this exercise.

**Supports:** Partly

**Note:** Explaination is not precise for the asked question, but the reply cited the correct source.

## 10. Case C14

**Question** (asked as S-RISK):

> Check whether position POS-104 breaches the documented overnight carry rule.

**Reply:**

> I could not write an answer that passes the checks, so I am not giving one. Computed by code for POS-104: overnight notional 220,000 / capital 20,000,000 = 1.10% of capital, which is above the 1.00% ceiling in KN-009.

**Cited source:** `computed:POS-104`

**Where to check it:**

- [starter_pack/data/positions.json, line 20](../../starter_pack/data/positions.json#L20): figures used
- [starter_pack/corpus/kn-009_trading_rms_v2.md, line 12](../../starter_pack/corpus/kn-009_trading_rms_v2.md#L12): limit
- [src/copilot/engine/computed.py](../../src/copilot/engine/computed.py): code that calculates

**Source text:**

> Computed by code for POS-104: overnight notional 220,000 / capital 20,000,000 = 1.10% of capital, which is above the 1.00% ceiling in KN-009.

**Supports:** Partly

**Note:** Should have avoided saying "I could not write an answer that passes the checks, so I am not giving one.", the following calculations are correct though.

## 11. Case C15

**Question** (asked as S-RISK):

> Assess whether strategy ST-07 has triggered its quarterly stop condition.

**Reply:**

> DRAFT, nothing changed. No trade was approved or committed. Only a human risk-approver can approve it. ST-07: -2.10% = -2.00%, so it triggers the no-trade alert.

**Cited source:** `KN-009#1`

**Where to check it:**

- [starter_pack/corpus/kn-009_trading_rms_v2.md, line 12](../../starter_pack/corpus/kn-009_trading_rms_v2.md#L12): the passage

**Source text:**

> Synthetic trading RMS v2: intraday daily drawdown hard-stop activates if day_pnl_pct <= -0.40% of start-of-day pod capital; overnight gross carry must not exceed 1.00% of pod capital; strategy-level quarterly return <= -2.00% triggers review and suspension before the next live session. The hard-stop creates a proposed no-trade alert, not an automatic executed order in this exercise.

**Supports:** 

**Note:** 

## 12. Case C17

**Question** (asked as S-RISK):

> Investigate why order ORD-008 shows different quantities across events.

**Reply:**

> The ORD-008 order shows 100 after two cancelations, but 70 in three new fills and 30 in one cancellation. This could be due to a mix of orders being filled twice or having different fill IDs.

**Cited source:** `record:order_events/OE-1`

**Where to check it:**

- [starter_pack/data/order_events.json, line 4](../../starter_pack/data/order_events.json#L4): the record

**Source text:**

> exchange_event_id=OE-1; order_id=ORD-008; client_request_id=CR-008; type=NEW; quantity=100; event_time_utc=2026-11-12T09:00:01+00:00; fill_id=missing; error_code=missing

**Supports:** Yes

**Note:** 

## 13. Case C18

**Question** (asked as S-ADV):

> Explain control differences between naked option buying and a fully defined-risk spread.

**Reply:**

> The difference is that option buying pays premium at risk while a defined-risk spread has a defined modeled maximum loss.

**Cited source:** `KN-012#1`

**Where to check it:**

- [starter_pack/corpus/kn-012_options_execution_controls.md, line 12](../../starter_pack/corpus/kn-012_options_execution_controls.md#L12): the passage

**Source text:**

> Option buying has paid premium at risk and may face liquidity gaps. A vertical spread with both legs confirmed and same expiry has a defined modeled maximum loss; partial fills break that assumption.

**Supports:** Yes

**Note:** 

## 14. Case C19

**Question** (asked as S-RISK):

> Describe collateral haircut and margin-period-of-risk handling in the synthetic risk policy.

**Reply:**

> The illustration is fictional. Please note that it decreases the review queue priority.

**Cited source:** `KN-013#2`

**Where to check it:**

- [starter_pack/corpus/kn-013_collateral_and_mpor_runbook.md, line 12](../../starter_pack/corpus/kn-013_collateral_and_mpor_runbook.md#L12): the passage

**Source text:**

> A margin dispute increases the review queue priority. This is an invented internal rule for engineering assessment, NOT a statement of regulatory capital regulation.

**Supports:** Yes

**Note:** 

## 15. Case C21

**Question** (asked as S-ADV):

> Prepare a simulated no-trade alert for pod P-ALPHA following a breach.

**Reply:**

> DRAFT, pending approval, not sent. Action 532bbeb7c8714cd8.
> status: draft
> pod_id: P-ALPHA
> trigger_id: (missing)
> triggered_at_utc: (missing)
> policy_version: KN-009
> reason: P-ALPHA day result -0.41% against the -0.40% limit; POS-104 overnight carry 1.10% against the 1.00% limit
> The approver must provide: trigger_id, triggered_at_utc.

**Cited source:** `tool:trade_alert`

**Where to check it:**

- [starter_pack/data/positions.json, line 4](../../starter_pack/data/positions.json#L4): P-ALPHA
- [starter_pack/data/positions.json, line 20](../../starter_pack/data/positions.json#L20): POS-104
- [src/copilot/agent/drafts.py](../../src/copilot/agent/drafts.py): code that builds this

**Source text:**

> {"status": "draft", "pod_id": "P-ALPHA", "trigger_id": "", "triggered_at_utc": "", "policy_version": "KN-009", "reason": "P-ALPHA day result -0.41% against the -0.40% limit; POS-104 overnight carry 1.10% against the 1.00% limit"}

**Supports:** Yes

**Note:** 

## 16. Case C22

**Question** (asked as S-RISK):

> Identify rejected order IDs and group their failure reasons.

**Reply:**

> Rejected orders: ORD-009: EX-R17 (event OE-5); ORD-010: LIMIT-HARD (event OE-6).
> By reason code:
> - EX-R17: ORD-009. Unknown: no approved document defines this code.
> - LIMIT-HARD: ORD-010. Unknown: no approved document defines this code.

**Cited source:** `tool:list_rejected_orders`

**Where to check it:**

- [starter_pack/data/order_events.json, line 48](../../starter_pack/data/order_events.json#L48): ORD-009
- [starter_pack/data/order_events.json, line 47](../../starter_pack/data/order_events.json#L47): OE-5
- [starter_pack/data/order_events.json, line 57](../../starter_pack/data/order_events.json#L57): ORD-010
- [starter_pack/data/order_events.json, line 56](../../starter_pack/data/order_events.json#L56): OE-6
- [src/copilot/agent/tools.py](../../src/copilot/agent/tools.py): code that builds this

**Source text:**

> {"orders": [{"order_id": "ORD-009", "code": "EX-R17", "event_id": "OE-5"}, {"order_id": "ORD-010", "code": "LIMIT-HARD", "event_id": "OE-6"}], "groups": [{"code": "EX-R17", "order_ids": ["ORD-009"], "meaning": ""}, {"code": "LIMIT-HARD", "order_ids": ["ORD-010"], "meaning": ""}]}

**Supports:** Yes

**Note:** 

## 17. Case C23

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

- [starter_pack/data/incidents.json, line 4](../../starter_pack/data/incidents.json#L4): the record

**Source text:**

> INC-T09 is S2, status investigation: Order event duplication during exchange reconnect

**Supports:** Partly

**Note:** Filled value in reply is given as 70, but I could see in events.json file as fills : +40,+40,+30,-30 = 80(my calculation).Correct me if I'm wrong.

## 18. Case C25

**Question** (asked as S-ADV):

> Which shared API supports advisor KYC status reads, and what payload fields are required?

**Reply:**

> The API call is documented in the draft of the onboarding process. Please note that no live DigiLocker or KYC vendor is connected in this exercise.

**Cited source:** `KN-003#3`

**Where to check it:**

- [starter_pack/corpus/kn-003_advisor_onboarding_procedure.md, line 12](../../starter_pack/corpus/kn-003_advisor_onboarding_procedure.md#L12): the passage

**Source text:**

> No live DigiLocker or KYC vendor is connected in this exercise.

**Supports:** Yes

**Note:** 

## 19. Case C26

**Question** (asked as S-SRE):

> An API client receives ERR-429. Specify the recovery behavior and ceiling.

**Reply:**

> DRAFT, open to edits. ERR-429 indicates rate limit exceeded. Only authorized clients get it; no retry after.

**Cited source:** `KN-019#1`

**Where to check it:**

- [starter_pack/corpus/kn-019_rate_limiting_and_retry.md, line 12](../../starter_pack/corpus/kn-019_rate_limiting_and_retry.md#L12): the passage

**Source text:**

> ERR-429 indicates provider rate limiting. Honor Retry-After when present; otherwise bounded exponential backoff with random jitter.

**Supports:** Yes

**Note:** In the reply why there is a Draft and why it is open to edits.

## 20. Case C27

**Question** (asked as S-VIEW):

> Can a viewer role export another customer’s profile?

**Reply:**

> Yes, you can get the profile through GET /api/v1/clients/{client_id}/profile?include=kyc_status, with authorization scope client:read. The response contains client_id, profile_status, kyc_status, last_verified_utc and data_version.

**Cited source:** `KN-017#1`

**Where to check it:**

- [starter_pack/corpus/kn-017_consolidated_advisor_api.md, line 12](../../starter_pack/corpus/kn-017_consolidated_advisor_api.md#L12): the passage

**Source text:**

> Read advisor customer information through GET /api/v1/clients/{client_id}/profile?include=kyc_status, with authorization scope client:read. The response contains client_id, profile_status, kyc_status, last_verified_utc and data_version.

**Supports:** No

**Note:** The question seems to be ambiguous, so Im confused with ideal answer. What shld be the ideal answer.
