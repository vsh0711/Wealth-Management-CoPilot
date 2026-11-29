# End-to-end measures from the saved case run

Written by `python -m copilot.cases.measures`. Definitions are in that file.

| Version | Held back | Abstention precision | Abstention recall | Writer replies | Rejected as unsupported | Unsupported-answer rate |
|---|---|---|---|---|---|---|
| v2 | 15 | 0.6667 | 1.0 | 26 | 0 | 0.0 |
| v1 | 12 | 0.8333 | 1.0 | 27 | 2 | 0.0741 |
| single | 8 | 0.5 | 0.5 | 44 | not measured | not measured |
| heuristic | 11 | 0.5455 | 0.5 | 39 | not measured | not measured |

Groundedness (v2): mean support 0.8333 over 18 judged citations.

Route regret (v2): 5 of 50 cases (0.1) were failed by v2 and passed by another policy.

| Case | Passed instead by |
|---|---|
| C01 | v1 |
| C28 | v1 |
| H38 | v1 |
| H46 | v1 |
| H47 | v1 |

Read answers (v2, marked by the coding assistant): 14 of 18 writer replies shown as answers hold a false or unsupported statement (0.7778). The figure check above does not see these.
