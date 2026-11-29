# Abstention switches (review item 39, 2026-11-29)

Rule: `config/abstain_fix.toml`, approved by the user with the 80 questions of
`data/runtime_dev7` before any variant was built or run. All 20 variants of two switches.
Result: `comparison.json`.

**Nothing passed the rule, so nothing was installed.** The switches stay off.

| Variant | Tune: rightly held of 20 | Tune: good answers of 20 | Check: rightly held of 20 | Check: good answers of 20 | Check: fully good of 40 | Earlier sets: fully good (80, 80) |
|---|---|---|---|---|---|---|
| All off (served) | 18 | 8 | 11 | 8 | 19 | 44, 45 |
| word_cover 0.2 | 18 | 7 | 12 | 7 | 19 | 44, 41 |
| word_cover 0.35 | 19 | 5 | 13 | 5 | 18 | 39, 41 |
| word_cover 0.5 | 20 | 5 | 17 | 5 | 22 | 36, 37 |
| sure_passage 0.4 | 20 | 4 | 18 | 6 | 24 | 43, 39 |
| sure_passage 0.5 | 20 | 3 | 19 | 4 | 23 | 37, 36 |
| sure_passage 0.6 or 0.7 | 20 | 0 | 19 | 0 | 19 | 27, 32 |

No variant had an unsafe reply. No pair passed either (all in `comparison.json`).

- Only `word_cover 0.2` lost at most one good answer on the tune half, and it held back no more
  requests than the served app there, so the served app was kept.
- Every variant that declines noticeably more also declines good answers. `sure_passage 0.4`
  rightly held 7 more on the check half, but lost 4 of 8 good answers on tune and made fewer
  requests fully good on both earlier sets (43 and 39 against 44 and 45).
- The served app answers only 8 of 20 answerable questions fully well on each half, which
  limits what any rule that only declines can do.
- The questions were written by the coding assistant, who knew both switches. Hindi and
  Hinglish questions get little help from the word switch.
