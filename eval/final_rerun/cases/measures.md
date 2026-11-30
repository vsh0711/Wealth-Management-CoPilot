# End-to-end measures from the saved case run

Written by `python -m copilot.cases.measures`. Definitions are in that file.

| Version | Held back | Abstention precision | Abstention recall | Writer replies | Rejected as unsupported | Unsupported-answer rate |
|---|---|---|---|---|---|---|
| v2 | 14 | 0.7143 | 1.0 | 26 | 0 | 0.0 |
| v1 | 11 | 0.9091 | 1.0 | 27 | 2 | 0.0741 |
| single | 8 | 0.5 | 0.5 | 44 | not measured | not measured |
| heuristic | 11 | 0.5455 | 0.5 | 39 | not measured | not measured |

Groundedness (v2): mean support not measured over 0 judged citations.

Route regret (v2): 5 of 50 cases (0.1) were failed by v2 and passed by another policy.

| Case | Passed instead by |
|---|---|
| C01 | v1 |
| C28 | v1 |
| H38 | v1 |
| H46 | v1 |
| H47 | v1 |
