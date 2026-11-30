# Questions that failed: dev

A question fails when the right answer is not in the top 5 results, or when a document that should be hidden shows up.
The reasons are automatic estimates.

## At a glance

| Setup | Failed | Showed a hidden or outdated document |
|---|---|---|
| baseline | 8 of 35 | 2 |
| R1 | 7 of 35 | 0 |
| R2-routed | 2 of 35 | 0 |
| R2-default-only | 3 of 35 | 0 |
| R2-hinglish-only | 3 of 35 | 0 |
| R3 | 1 of 6 | 0 |

## Our setup (R2-routed): 2 failed

### RQ-008: How are long and short bets combined into one overall figure?

- **Expected:** "gross_exposure_inr is sum of absolute signed position notionals; net_exposure_inr is sum of signed position notionals; eod_exposure_inr is a closing snapshot, not an intraday limit." (KN-011)
- **Why:** No words in common with the answer, and meaning search did not bridge the gap.
- **Top results instead:** KN-012 Options execution controls; KN-004 Redemption operational policy v2

### RQ-009: What gets subtracted when estimating loss if a counterparty fails?

- **Expected:** "For this synthetic risk experiment, exposure at default is stress exposure over a five-business-day margin period of risk (MPOR) plus unsettled variation margin, less eligible collateral after a 10% illustrative haircut." (KN-013)
- **Why:** No words in common with the answer, and meaning search did not bridge the gap.
- **Top results instead:** KN-009 Trading RMS v2; KN-018 Access scopes and revocation; KN-023 AI runtime budgets

## Every failed question, by setup

`x` means that setup failed the question.

| Question | baseline | R1 | R2-routed | R2-default-only | R2-hinglish-only | R3 |
|---|---|---|---|---|---|---|
| RQ-004: May we guess the price rise figure when a savings plan leaves it blank? | x | x |  |  |  |  |
| RQ-005: Which proofs have to be collected before a new adviser goes live? | x | x |  |  |  |  |
| RQ-008: How are long and short bets combined into one overall figure? | x | x | x | x | x |  |
| RQ-009: What gets subtracted when estimating loss if a counterparty fails? | x | x | x | x | x |  |
| RQ-010: How should a throttled client space out its repeat attempts? | x | x |  |  | x |  |
| RQ-020: Pull up INC-P09 |  |  |  |  |  | x |
| RQ-027: गलत पंक्ति वाली इवेंट फ़ाइल का क्या करना चाहिए? | x | x |  | x |  |  |
| RQ-029: What was the withdrawal cutoff rule in force then? | x |  |  |  |  |  |
| RQ-030: Which withdrawal cutoff applies now that the newer policy has started? | x |  |  |  |  |  |
| RQ-031: Compare the old and new redemption cutoff times |  | x |  |  |  |  |
