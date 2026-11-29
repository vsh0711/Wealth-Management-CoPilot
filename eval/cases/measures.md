# End-to-end measures from the saved case run

Written by `python -m copilot.cases.measures`. Definitions are in that file.

| Version | Held back | Abstention precision | Abstention recall | Writer replies | Rejected as unsupported | Unsupported-answer rate |
|---|---|---|---|---|---|---|
| v2 | 10 | 0.4 | 0.3333 | 33 | 1 | 0.0303 |
| v1 | 7 | 0.7143 | 0.4444 | 34 | 2 | 0.0588 |
| single | 10 | 0.4 | 0.5 | 44 | not measured | not measured |
| heuristic | 11 | 0.5455 | 0.5 | 39 | not measured | not measured |

Groundedness (v2): mean support 0.725 over 20 judged citations.

Route regret (v2): 9 of 50 cases (0.18) were failed by v2 and passed by another policy.

| Case | Passed instead by |
|---|---|
| C06 | v1 |
| C19 | v1 |
| C28 | v1 |
| H36 | heuristic, single |
| H37 | heuristic, single, v1 |
| H38 | heuristic, single, v1 |
| H39 | heuristic |
| H45 | single |
| H48 | v1 |
