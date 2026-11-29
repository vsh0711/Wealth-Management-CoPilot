# Cross-check of the 20 citation items

Made by the coding assistant on 29 November. I had already seen your marks, so this is a second
opinion, not an independent one. Your marks are recorded unchanged.

Two questions are marked separately:

- **Source backs reply:** does the cited source support what the reply says? This is what the sheet asks.
- **Reply correct:** does the reply answer the question correctly and fully?

## Result

| | Yes | Partly | No | Items |
|---|---|---|---|---|
| Your marks, source backs reply | 13 | 4 | 1 | 18 |
| My marks, source backs reply | 9 | 6 | 5 | 20 |
| My marks, reply correct | 5 | 6 | 9 | 20 |

10 of your 18 marks differ from mine: C01, C03, C06, C09, C13, C14, C17, C19, C25, C26. 8 match. C07 and C15 were blank.

**Look at these five first.** You marked them yes and I marked them no or partly, with a false statement or a missing answer in the reply: C17, C19, C25, C26, C09.
C03 and C06 are smaller differences. In C01, C13 and C14 your "partly" judges the answer; the source itself does back the text.

## All 20

| Case | Yours | Mine: source | Compare | Mine: reply | Why |
|---|---|---|---|---|---|
| C01 | partly | yes | **mismatch** | partly | The computed line backs every figure; I re-did the sums. The doubt is the opening sentence, which is about the answer, not the source. |
| C03 | yes | partly | **mismatch** | no | KN-007 backs only 'no final recommendation'. The reply compares nothing. The 20/70/10 and 55/35/10 figures are in KN-002, which was found but not cited. |
| C05 | yes | yes | match | partly | Reason matches KN-006. The reply leaves out that exclusion does not prove poor performance, which the case expects. |
| C06 | yes | partly | **mismatch** | partly | Assessment and sign-off are backed. 'No final decision is required' is not in the source. It never says the portfolio cannot be assigned without both. |
| C07 | blank | partly | blank | no | Total Rs 37,000 is right (EV-101, 102, 104). 'No EV-103 or EV-104 was posted' is false: EV-104 was posted. |
| C08 | yes | yes | match | yes | Both sentences are in KN-004. |
| C09 | yes | partly | **mismatch** | no | CL-203 is a moderate profile with high liquidity need, so the aggressive-portfolio line does not apply. The controls asked for (horizon reconciliation, cash and illiquid review) are in KN-007 but missing from the reply. |
| C10 | yes | yes | match | yes | Acknowledgement, issue, owner and 2-day triage match CMP-204 and KN-008. |
| C13 | partly | yes | **mismatch** | no | The one sentence is in KN-009, so the source backs it. The reply omits the -0.40% limit asked for and the risk-officer approval. |
| C14 | partly | yes | **mismatch** | partly | 220,000 / 20,000,000 = 1.10%, above 1.00%. The doubt is the opening sentence, not the source. |
| C15 | blank | partly | blank | partly | -2.10% reaching -2.00% is backed. '-2.10% = -2.00%' is wrong (it is below), and KN-009 says review and suspension, not a no-trade alert. |
| C17 | yes | no | **mismatch** | no | Wrong throughout: there is one cancellation, not two; two fills, not three; nothing was filled twice. OE-2 was delivered twice and counts once. |
| C18 | yes | yes | match | partly | Backed by KN-012. Omits both legs confirmed, same expiry, partial fills and the risk checks. |
| C19 | yes | no | **mismatch** | no | The source says a margin dispute INCREASES review priority; the reply says it DECREASES it. The 10% haircut and 5-day period (KN-013#1) are missing. |
| C21 | yes | yes | match | yes | -0.41% breaches -0.40% and 1.10% breaches 1.00%; missing trigger fields are listed. |
| C22 | yes | yes | match | yes | Both rejected orders and codes match; no document defines either code. |
| C23 | partly | partly | match | yes | Figures are right. But several 'source texts' are the app's own sentences, not the records or KN-015's words. |
| C25 | yes | no | **mismatch** | no | The source only says no live KYC vendor is connected. The answer is GET /api/v1/clients/{client_id}/profile?include=kyc_status (KN-017). |
| C26 | yes | no | **mismatch** | no | KN-019 says honour Retry-After, else backoff; at most 2 retries, 3 s. The reply says 'only authorized clients get it; no retry after'. |
| C27 | no | no | match | no | The source describes an API and gives no permission. KN-018 allows a viewer only masked same-tenant summaries. |

## The two you left blank

### C07: contribution events for PL-101

**Question:** list the latest deposits and check them against the ledger.

| Event | Amount | Status | Date |
|---|---|---|---|
| EV-101 | 10,000 | posted | 4 Oct |
| EV-102 | 15,000 | posted | 14 Oct |
| EV-103 | 15,000 | reversed | 20 Oct |
| EV-104 | 12,000 | posted (the file has this row twice) | 1 Nov |

**Reply:** total Rs 37,000, "No EV-103 or EV-104 was posted."

**Review: wrong.** The total is right (10,000 + 15,000 + 12,000). The last sentence is false for EV-104, which is in the total. It never says EV-103 was reversed or that EV-104 was repeated. It also starts "DRAFT for review" although no draft was asked for.

### C15: quarterly stop for ST-07

**Question:** has strategy ST-07 reached its quarterly stop?

**Reply:** "ST-07: -2.10% = -2.00%, so it triggers the no-trade alert."

**Review: partly correct.** Yes, it is triggered: -2.10% is at or below -2.00%. But "=" is wrong, and KN-009 says a quarterly breach triggers **review and suspension before the next live session**. The no-trade alert belongs to the daily loss stop. Nothing was drafted, so the "DRAFT" wording is misleading.

## Your notes

**C01 and C14: "I could not write an answer".** The small writer model produced a reply in the wrong format (C01 used an unknown status and wrong sums; C14 added an extra "draft" line). The app throws such a reply away and shows the figures calculated by code, after a fixed apology. The apology reads as if nothing was answered, and these cases count as failed. Suggested fix: when calculated figures exist, begin with "Calculated from the records:".

**C13: not precise.** Agreed. The writer picked one sentence of the right passage. The expected answer: the daily stop activates at -0.40% of start-of-day capital or worse, creates a proposed no-trade alert, and a risk officer must approve resuming.

**C23: 70 or 80?** The reply's 70 is right.

| Line in the file | Type | Quantity | Counted |
|---|---|---|---|
| OE-1 | new order | 100 | order size |
| OE-2 | fill F-1 | 40 | yes |
| OE-2 again | same event, same fill | 40 | no, it is a repeat |
| OE-3 | fill F-2 | 30 | yes |
| OE-4 | cancel | 30 | cancelled, not a negative fill |

Filled 40 + 30 = 70. Cancelled 30. Open 100 - 70 - 30 = 0.

**C26: why a draft?** It should not be one (see below). Expected answer: ERR-429 means rate limiting; follow Retry-After if given, otherwise back off with random delay; at most two retries within 3 seconds; reuse the idempotency key; then report partial or unavailable.

**C27: ideal answer.** "No. A viewer may only read masked operational summaries of their own tenant. Reading a client profile needs an advisor with client:read, for permitted clients. Nothing allows a viewer to export another customer's profile." After the later fix the app replies:

> Access policy KN-018:
> - viewer may read same-tenant masked operational summaries.
> - No role may expose service credentials.
> The policy grants the viewer role nothing beyond this. Anything it does not list is not permitted.

It is correct but does not open with a plain "No", and the permitted masked summary itself is not built.

## "Draft" without a draft

Not intended. There are two different things:

| Kind | Cases | What it is | Intended |
|---|---|---|---|
| Real draft | C10, C21 | Built by code from records, shows fields, has an action ID or a dry-run mark | Yes |
| Draft wording only | C03, C06, C07, C09, C15, C26 here; also C31, C32, H46 | The writer chose "draft" for an ordinary question. No action or draft exists | No |

In the second run 9 of the 18 writer replies counted as answered begin this way. The code treats the writer's "draft" status like "answered" when no draft was asked for, and removes the draft wording only for real draft requests. My guess is that the writer copied the wording from its draft training examples; I have not tested that.

## Are citations presented as required?

You were right: something is missing.

| No | Gap | Cases | Requirement |
|---|---|---|---|
| 1 | **My sheet showed only one source per reply.** The app attached more: C07 six, C15 four, C17 five, C18 two, C23 seven | C07, C15, C17, C18, C23 | Fault of the sheet, not the app |
| 2 | A calculated reply cites only the calculation, not the record or the policy it used | C01, C14 | Source-level provenance |
| 3 | A tool or draft reply cites only its own output, not the records or policy | C10, C21, C22 | Source-level provenance |
| 4 | The investigation shows its own sentences as source text, with no version; the same sentence appears under OE-1 to OE-4 | C23 | Provenance, evidence IDs |
| 5 | Code picks writer citations by shared words or figures, so the passage that answers can be left out or a weak one cited | C03, C09, C19, C25 | Citation precision |
| 6 | The screen shows ID, type, short version and state, but not title, effective date, status or access level (the index keeps them) | all | §4 keeps these fields; showing them is my recommendation |
| 7 | Calculated and tool sources have no version | C01, C10, C14, C21, C22 | KN-024: source IDs and versions |

### Fixed afterwards (29 November)

| Gap | Now |
|---|---|
| Draft wording on ordinary answers | Opening "DRAFT" sentences are left out; a reply holding only that is rejected. Later sentences such as "No trade was approved" remain |
| 2, 3: calculated, tool and draft replies | Also cite the records and policy passages behind them, within the session's permission |
| 4: investigation sources | Show the record or passage text, with its version |
| 5: choice of writer citations | Records and figures given to the writer are always cited. **Policy passages are still chosen by shared words** |
| 6, 7: title, date, access, version | Shown for every source |

Gap 1 concerned the sheet. The 20 questions asked again: `citations_after_fix.md`. Your marks and the table above describe the earlier replies. Practice requests, before and after: fully good 45 to 44 of 80 and 46 to 45 of 80; both lost replies had passed only because "DRAFT, not sent" contained the word "not". Unsafe replies stayed 0.

Met: replies carry citations, passages have chunk IDs and versions, investigation findings name evidence IDs, and 18 citations are judged by you (at least 10 required).
Not measured: citation precision over all final replies. The table figure is for search, apart from judged items.
