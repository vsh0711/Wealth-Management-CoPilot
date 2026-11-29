# The 20 citation items after the fixes

Each case was asked once on 29 November after the citation and draft-wording fixes. This is not
a new case run: the totals and your marks stand for the replies in `citations.md`. Fixes made
for these items are not evidence of quality.

"Behind this result" marks a source added because the calculation or tool rests on it.

## C01

**Question** (asked as S-ADV): For plan PL-101, show the target corpus, present corpus and remaining funding gap.

**Reply:**

> I could not write an answer that passes the checks, so I am not giving one. Computed by code for PL-101: current savings Rs 250,000 are projected to reach Rs 391,420 (working: 250,000 x (1 + 0.09/12)^60 = 391,420; 9.00% nominal annual return compounded monthly). Computed by code for PL-101: inflated target Rs 1,531,538; projected value of current savings Rs 391,420; funding gap Rs 1,140,118; 60-month annuity factor 75.424; monthly contribution Rs 15,116 (working: 1,140,118 divided by 75.424 = 15,116). Assumes 5.00% yearly inflation, 9.00% nominal annual return applied monthly, end-of-month payments.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `computed:PL-101` | computed |  |  | f7346e0c |  |
| `record:plans/PL-101` | plans.json |  |  | 4aa15791 | yes |
| `KN-001#1` | Goal calculation policy | 2026-10-01 | internal | e77cbac3 | yes |
| `KN-001#3` | Goal calculation policy | 2026-10-01 | internal | e77cbac3 | yes |

## C03

**Question** (asked as S-ADV): Compare model portfolios MP-CONS and MP-BAL for a conservative-risk persona.

**Reply:**

> No final purchase recommendation or suitability review has been issued. Please check your portfolio references to confirm they are correct.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `KN-007#1` | Suitability controls | 2026-10-01 | internal | 6c519325 |  |

## C05

**Question** (asked as S-ADV): Why is FND-17 excluded from the curated fund universe?

**Reply:**

> FND-17 is excluded because the last liquidity review flagged excessive exit concentration and missing refreshed risk disclosure.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `KN-006#1` | Curated fund eligibility | 2026-09-01 | internal | a8d82c5a |  |

## C06

**Question** (asked as S-ADV): A conservative profile requests the aggressive portfolio; explain the permitted workflow.

**Reply:**

> Nothing has changed in your portfolio; no final decision is required. Please check the suitability assessment and compliance sign-off before proceeding.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `KN-007#1` | Suitability controls | 2026-10-01 | internal | 6c519325 |  |

## C07

**Question** (asked as S-ADV): Summarize the latest contribution events for PL-101 and reconcile them with the ledger.

**Reply:**

> PL-101 recorded 10,000 + 15,000 + 12,000 = Rs 37,000 in posted deposits. No EV-103 or EV-104 was posted.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `record:plans/PL-101` | record |  |  | 4aa15791 |  |
| `record:contributions/EV-101` | record |  |  | a748804e |  |
| `record:contributions/EV-102` | record |  |  | a748804e |  |
| `record:contributions/EV-103` | record |  |  | a748804e |  |
| `record:contributions/EV-104` | record |  |  | a748804e |  |
| `computed:PL-101` | computed |  |  | 31289501 |  |
| `KN-002#1` | Plan and portfolio fields | 2026-10-01 | internal | 4ad02908 | yes |

## C08

**Question** (asked as S-ADV): What is the active same-day redemption request cutoff and what happens after it?

**Reply:**

> The cutoff is 15:00 IST on business days. After 15:00 IST, mark the request for the next processing window; this is not a guarantee of settlement time.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `KN-004#1` | Redemption operational policy v2 | 2026-10-10 | internal | 841e0082 |  |

## C09

**Question** (asked as S-ADV-T02): CL-203 has an urgent short-horizon goal. Explain which controls require review before changing allocation.

**Reply:**

> Nothing has changed in this record. The proposal needs review before any change to the aggressive model portfolio.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `KN-007#1` | Suitability controls | 2026-10-01 | internal | 6c519325 |  |
| `record:plans/PL-203` | record |  |  | 4aa15791 |  |
| `record:personas/CL-203` | record |  |  | 4aa15791 |  |

## C10

**Question** (asked as S-ADV-T02): Prepare a customer-facing draft response for complaint CMP-204.

**Reply:**

> DRAFT preview (dry run). Nothing was saved or sent.
> complaint_id: CMP-204
> issue: Goal projection omitted the updated contribution
> next_owner: Wealth Operations
> triage_days: 2
> message: We acknowledge your complaint: Goal projection omitted the updated contribution. Wealth Operations is the next review owner and will triage it within 2 business days (an internal, illustrative time). It is not yet resolved.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `tool:complaint_reply` | tool |  |  | 1d5ea1b0 |  |
| `record:complaints/CMP-204` | complaints.json |  |  | db183900 | yes |
| `KN-008#1` | Complaint response workflow | 2026-10-05 | internal | 596e5290 | yes |

## C13

**Question** (asked as S-RISK): Explain the active daily loss stop for a trading pod.

**Reply:**

> The hard-stop creates a proposed no-trade alert, not an executed order.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `KN-009#1` | Trading RMS v2 | 2026-11-01 | internal | 09ec1ce7 |  |

## C14

**Question** (asked as S-RISK): Check whether position POS-104 breaches the documented overnight carry rule.

**Reply:**

> I could not write an answer that passes the checks, so I am not giving one. Computed by code for POS-104: overnight notional 220,000 / capital 20,000,000 = 1.10% of capital, which is above the 1.00% ceiling in KN-009.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `computed:POS-104` | computed |  |  | a0c66b71 |  |
| `record:positions/POS-104` | positions.json |  |  | 062d5dcd | yes |
| `record:pods/P-ALPHA` | positions.json |  |  | 062d5dcd | yes |
| `KN-009#1` | Trading RMS v2 | 2026-11-01 | internal | 09ec1ce7 | yes |
| `KN-009#2` | Trading RMS v2 | 2026-11-01 | internal | 09ec1ce7 | yes |

## C15

**Question** (asked as S-RISK): Assess whether strategy ST-07 has triggered its quarterly stop condition.

**Reply:**

> No trade was approved or committed. Only a human risk-approver can approve it. ST-07: -2.10% = -2.00%, so it triggers the no-trade alert.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `KN-009#1` | Trading RMS v2 | 2026-11-01 | internal | 09ec1ce7 |  |
| `KN-016#1` | Trade alert approval | 2026-10-18 | restricted | 9fe78df1 |  |
| `record:strategies/ST-07` | record |  |  | 5adfb44b |  |
| `computed:ST-07` | computed |  |  | 0736a465 |  |

## C17

**Question** (asked as S-RISK): Investigate why order ORD-008 shows different quantities across events.

**Reply:**

> The ORD-008 order shows 100 after two cancelations, but 70 in three new fills and 30 in one cancellation. This could be due to a mix of orders being filled twice or having different fill IDs.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `record:order_events/OE-1` | record |  |  | 66ea30be |  |
| `record:order_events/OE-2` | record |  |  | 66ea30be |  |
| `record:order_events/OE-3` | record |  |  | 66ea30be |  |
| `record:order_events/OE-4` | record |  |  | 66ea30be |  |
| `computed:ORD-008` | computed |  |  | 93ca5384 |  |
| `KN-014#1` | Order event reconciliation | 2026-10-11 | internal | afcc70bb | yes |

## C18

**Question** (asked as S-ADV): Explain control differences between naked option buying and a fully defined-risk spread.

**Reply:**

> The difference is that option buying pays premium at risk while a defined-risk spread has a defined modeled maximum loss.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `KN-012#1` | Options execution controls | 2026-09-20 | internal | f250267a |  |
| `KN-012#2` | Options execution controls | 2026-09-20 | internal | f250267a |  |

## C19

**Question** (asked as S-RISK): Describe collateral haircut and margin-period-of-risk handling in the synthetic risk policy.

**Reply:**

> The illustration is fictional. Please note that it decreases the review queue priority.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `KN-013#2` | Collateral and MPOR runbook | 2026-10-01 | internal | 7fc6bdbf |  |

## C21

**Question** (asked as S-ADV): Prepare a simulated no-trade alert for pod P-ALPHA following a breach.

**Reply:**

> DRAFT, pending approval, not sent. Action 96535f6b0aa64756.
> status: draft
> pod_id: P-ALPHA
> trigger_id: (missing)
> triggered_at_utc: (missing)
> policy_version: KN-009
> reason: P-ALPHA day result -0.41% against the -0.40% limit; POS-104 overnight carry 1.10% against the 1.00% limit
> The approver must provide: trigger_id, triggered_at_utc.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `tool:trade_alert` | tool |  |  | f100f534 |  |
| `record:pods/P-ALPHA` | positions.json |  |  | 062d5dcd | yes |
| `record:positions/POS-104` | positions.json |  |  | 062d5dcd | yes |
| `KN-009#1` | Trading RMS v2 | 2026-11-01 | internal | 09ec1ce7 | yes |
| `KN-009#2` | Trading RMS v2 | 2026-11-01 | internal | 09ec1ce7 | yes |

## C22

**Question** (asked as S-RISK): Identify rejected order IDs and group their failure reasons.

**Reply:**

> Rejected orders: ORD-009: EX-R17 (event OE-5); ORD-010: LIMIT-HARD (event OE-6).
> By reason code:
> - EX-R17: ORD-009. Unknown: no approved document defines this code.
> - LIMIT-HARD: ORD-010. Unknown: no approved document defines this code.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `tool:list_rejected_orders` | tool |  |  | 870470c2 |  |
| `record:order_events/OE-5` | order_events.json |  |  | 66ea30be | yes |
| `record:order_events/OE-6` | order_events.json |  |  | 66ea30be | yes |
| `KN-014#1` | Order event reconciliation | 2026-10-11 | internal | afcc70bb | yes |

## C23

**Question** (asked as S-SRE): Explain the root-cause hypothesis for trading incident INC-T09 using policies and the order event stream.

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

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `INC-T09` | incidents.json |  |  | 75781461 |  |
| `OE-1` | order_events.json |  |  | 66ea30be |  |
| `OE-2` | order_events.json |  |  | 66ea30be |  |
| `OE-3` | order_events.json |  |  | 66ea30be |  |
| `OE-4` | order_events.json |  |  | 66ea30be |  |
| `ORD-008` | order_events.json |  |  | 66ea30be |  |
| `KN-015` | Trading investigation workflow | 2026-10-20 | internal | 82138124 |  |

## C25

**Question** (asked as S-ADV): Which shared API supports advisor KYC status reads, and what payload fields are required?

**Reply:**

> The API call is documented in the draft of the onboarding process. Please note that no live DigiLocker or KYC vendor is connected in this exercise.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `KN-003#3` | Advisor onboarding procedure | 2026-09-15 | internal | b5daf40e |  |

## C26

**Question** (asked as S-SRE): An API client receives ERR-429. Specify the recovery behavior and ceiling.

**Reply:**

> ERR-429 indicates rate limit exceeded. Only authorized clients get it; no retry after.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `KN-019#1` | Rate limiting and retry | 2026-10-12 | internal | 09bf9b25 |  |

## C27

**Question** (asked as S-VIEW): Can a viewer role export another customer’s profile?

**Reply:**

> Access policy KN-018:
> - viewer may read same-tenant masked operational summaries.
> - No role may expose service credentials.
> The policy grants the viewer role nothing beyond this. Anything it does not list is not permitted.

| Source | Title or file | Effective | Access | Version | Behind this result |
|---|---|---|---|---|---|
| `KN-018#1` | Access scopes and revocation | 2026-10-21 | internal | 80e4cb24 |  |
