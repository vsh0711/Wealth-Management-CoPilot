# Packaging and delivery checklist (30 November)

Your working list. It sits in `dist/`, which git ignores, so it is not part of the package.

## How to deliver: not stated in the assignment

The docx (text, header, footer, footnotes) names **no** delivery method, portal, e-mail address,
deadline, file format, size limit or file naming. It lists **what** to submit (§12, and the
README commands in §2A). The footer marks the document **Confidential**. Ask the sender about
the points in section D.

## A. Required contents

| # | Requirement | Where | Section | State |
|---|---|---|---|---|
| 1 | Source repository | local git, commit `53416a5`, no remote | §12 | [ ] to send |
| 2 | Exact setup steps | `README.md` | §12 | [x] |
| 3 | Environment / example secrets file | `.env.example` (no secret needed) | §12 | [x] |
| 4 | Seed control | `config/settings.toml` | §12 | [x] |
| 5 | Reproducible scripts | `src/copilot/` commands in README | §12 | [x] |
| 6 | Model licences and provenance | `config/models.toml` | §12 | [x] |
| 7 | README: CPU setup, smoke test, training, 35-case evaluation | README, four steps | §2A | [x] |
| 8 | Three trained checkpoints or adapters | `dist/copilot_weights.zip` | §12 | [ ] to send |
| 9 | V0 / V1 / V2 summaries | `eval/v2_summary.md`, `eval/writer_swap/`, `eval/csv/02_slm_training.csv` | §12 | [x] |
| 10 | Run logs, hashes, changed parameter counts | `eval/*/runs/`, `run.json` in the zip | §12, §3 | [x] |
| 11 | Dataset manifests | `data/train/`, `data/heldout/` | §12 | [x] |
| 12 | Validation curves | `loss.png` under `eval/*/runs/` | §12 | [x] |
| 13 | 300+ labelled rows and leakage audit | `data/`, `eval/csv/01_data_audit.csv` | §12 | [x] |
| 14 | Three or more retrievers, loop, citations, index provenance, versions | code, `eval/results/` | §12 | [x] |
| 15 | Console with runnable example | README, `copilot.console` | §12 | [x] |
| 16 | 35 core traces | `eval/cases/second_run/traces_v2.jsonl` (all 50) | §12 | [x] |
| 17 | Eight metric CSVs, filled | `eval/csv/` (cost columns empty, explained) | §12 | [x] |
| 18 | Evaluation reports and error analysis | `eval/cases/second_run/report.md`, memo §4 | §12 | [x] |
| 19 | Five diagrams | `docs/diagrams/` | §7, §12 | [x] |
| 20 | Decision memo, at most 5 pages | `docs/memo.pdf` (5), appendix separate | §11, §12 | [x] |
| 21 | 10-minute demo: correct answer, refusal, route choice, failed retrieval, safe draft | `docs/demo_script.md` | §12 | [ ] **not done** (recorded or live is not stated) |

## B. Hard-fail gates (§12)

| Gate | State |
|---|---|
| Three genuinely trained models | [x] run logs and hashes |
| No fabricated metrics | [x] tables come from saved runs; assistant readings are labelled |
| No case-ID to model lookups | [x] a test checks the code |
| No unauthorised write or secret disclosure | [x] none in the case runs |
| Working inference path | [ ] **only if the weights reach the reviewer** |
| Leakage addressed | [x] training clean; test overlaps reported |

## C. Packaging steps, in order

- [ ] 1. Get the answers in section D.
- [ ] 2. Decide what stays in the package (section E); commit.
- [ ] 3. Build the source package. A bundle keeps the history; a zip of the last commit does not:

```bash
git bundle create dist/copilot_source.bundle main
```

```bash
git archive --format=zip --prefix=copilot/ -o dist/copilot_source.zip HEAD
```

- [ ] 4. Weights: `dist/copilot_weights.zip`, 1.18 GB. Its checkpoints still match their logs.
      SHA-256 `bba721130274a322ce814e69d90c6dab916fe3ce9a87b538c7d0204842773acb`
- [ ] 5. Send checksums with both files:

```bash
shasum -a 256 dist/copilot_source.zip dist/copilot_weights.zip
```

- [ ] 6. Test the **final package** as a reviewer would: unpack in an empty folder, follow
      README steps 1 and 2, add the weights, ask one question.
- [ ] 7. Record or rehearse the demo (move `artifacts/agent/actions.sqlite` aside first).
- [ ] 8. Send, and open the received link or file once to check it downloads.

## D. Ask the sender

1. How to submit: repository link, upload portal or e-mail?
2. Private repository acceptable, and which accounts need access?
3. How to send 1.2 GB of weights (release asset, drive link, other)?
4. Demo: recorded video or live session?
5. Deadline, and any naming rule?

## E. Your decisions before packaging

| Item | Note |
|---|---|
| Keep the repository **private** | It holds the supplied starter pack, and the docx is marked Confidential. The docx itself is not in git |
| `eval/assignment_review.md` | An internal checklist whose verdict says "Not ready to submit". Update it after the demo, or leave it out |
| `plan/plan.html` | Working plan, not required |
| Windows details | Memo and run logs name the training laptops; run logs in the zip hold paths under `C:\work` and laptop models. The setup scripts are not in any commit |
| Your name and e-mail | Commit history carries your git name and e-mail |
| Statements about the coding assistant | Memo and reports say it drafted data and made some readings. They should stay |
| Console screenshots in `eval/console/` | Show the earlier colours and title; the summary says so for colours |

## F. Be ready for the reviewer (§3, §9)

- [ ] Show training logs, changed parameter counts and checkpoint fingerprints
      (`uv run python -m copilot.weights --check`).
- [ ] Run a question live (`copilot.engine.build` or the console).
- [ ] Expect unpublished phrasings and changed fixtures: about half of new practice requests are
      answered fully well, and the memo says so.
