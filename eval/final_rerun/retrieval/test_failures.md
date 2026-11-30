# Questions that failed: test

A question fails when the right answer is not in the top 5 results, or when a document that should be hidden shows up.
The reasons are automatic estimates.

## At a glance

| Setup | Failed | Showed a hidden or outdated document |
|---|---|---|
| baseline | 6 of 34 | 3 |
| R1 | 4 of 34 | 0 |
| R2-routed | 0 of 34 | 0 |
| R2-default-only | 1 of 34 | 0 |
| R2-hinglish-only | 0 of 34 | 0 |
| R3 | 0 of 7 | 0 |

## Our setup (R2-routed): 0 failed

Nothing failed.

## Every failed question, by setup

`x` means that setup failed the question.

| Question | baseline | R1 | R2-routed | R2-default-only | R2-hinglish-only | R3 |
|---|---|---|---|---|---|---|
| RQ-042: Is a cautious investor allowed to move into a high risk mix without extra sign-off? | x | x |  |  |  |  |
| RQ-069: क्या निवेश सलाह देने वाला सहायक पक्की खरीद की सिफारिश कर सकता है? | x | x |  | x |  |  |
| RQ-070: Which pod drawdown limit applied on the last day of October? | x |  |  |  |  |  |
| RQ-071: What is the overnight carry ceiling under the rules in force today? | x |  |  |  |  |  |
| RQ-072: How did trading risk thresholds change between the two RMS releases? |  | x |  |  |  |  |
| RQ-073: Correct order of steps when switching to the standby database | x |  |  |  |  |  |
| RQ-074: What did the earlier failover runbook say, compared with the replacement? | x | x |  |  |  |  |
