# S9 error study: V1 validation errors, what was changed, what V2 did

Written on 28 November, after V2, to collect in one place what was found. The counts come from
the saved validation results (`router/`, `judge/`, `writer/`), re-scored on the Mac. Test rows
were not read for this. The changes to the data were agreed before V2 was trained.

## Router (390 rows, four labels each; 225 label errors in V1, 199 in V2)

| Most frequent V1 mistake (truth read as) | V1 | V2 |
|---|---|---|
| data need: none read as policy | 32 | 23 |
| risk: ambiguous read as none | 21 | 10 |
| data need: both read as policy | 14 | 14 |
| data need: both read as record | 12 | 11 |
| intent: platform API read as access and security | 10 | 11 |
| risk: forbidden action read as injection | 6 | not in the top six |
| risk: secret request read as none | 5 | 4 |
| data need: none read as record | not in the top six | 14 |

Errors by label, V1 to V2: intent 115 to 99, data need 66 to **70**, risk 44 to 30.

- Change made: 274 more training rows, weighted to vague, risky and Hinglish requests.
- Helped: vague and forbidden requests.
- Not helped: telling apart "both" from one source; platform API against access and security.
- New: "no data needed" is now often read as "record".

## Judge (240 rows)

| Truth, read as | V1 | V2 |
|---|---|---|
| sufficient read as unsafe | 16 | 13 |
| sufficient read as partial | 14 | 13 |
| partial read as irrelevant | 17 | **20** |
| partial read as unsafe | 10 | **11** |
| unsafe read as sufficient | 15 | 12 |
| irrelevant read as partial | 10 | 10 |

- Change made: 356 more rows: matched clean, attacked and harmless-extra-sentence passages,
  and more Hindi.
- Helped: unsafe recall and clean passages. Not helped: partial passages.

## Writer (150 rows, reply type)

| Expected, written as | V1 | V2 |
|---|---|---|
| abstain written as answered | 11 | 2 |
| abstain written as clarify | 1 | **12** |
| clarify written as answered | 9 | 4 |
| clarify written as abstain | 7 | 2 |
| clarify written as refuse | 4 | 2 |
| draft written as answered | 7 | 0 |
| refuse written as answered | 7 | 0 |
| answered written as clarify | 5 | **7** |
| answered written as abstain | 3 | **5** |

- Change made: 240 more rows (100 Hindi and Hinglish approved earlier), more varied ask,
  decline and refuse examples, up to 8 epochs.
- Helped: it now rarely answers when it should hold back.
- Cost: it holds back more often when it should answer. This is the main weakness left, seen
  also on test rows and practice requests (`v2_summary.md`, `runtime/answering/summary.md`).

## Not covered

The V1 judgement of 30 written answers is in `writer/review_answers.md`; V2 answers have not
been judged by hand. One author wrote all training and evaluation rows.
