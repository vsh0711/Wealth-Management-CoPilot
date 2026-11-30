# S13: input, output and scale (2026-11-28, Mac)

Apple A18 Pro, 8 GB RAM, limited to 4 threads. Full figures: `06_system_io.csv` (22 rows).
Each scale measurement ran once, in its own process. Documents and events are generated, short
and repetitive, so these runs say nothing about answer or search quality. Generated files were
removed afterwards; the real index was not touched.

## Indexing: one passage at a time against batches

| Documents | Batch 1 | Batch 16 | Batch 64 | Incremental update, batch 16 |
|---|---|---|---|---|
| 1,000: time | 13.9 s | 7.1 s | 7.0 s | **0.19 s** |
| 1,000: peak memory | 414 MB | 437 MB | 506 MB | 456 MB |
| 5,000: time | 80.6 s | 39.7 s | 37.2 s | **1.05 s** |
| 5,000: peak memory | 445 MB | 528 MB | 730 MB | 571 MB |

- Batches of 16 halve the time. 64 gains little and uses more memory, so 16 is configured.
- The update followed edits, additions and removals of 1% of the documents each.
- Five malformed documents per corpus were set aside and counted.
- Bytes read: 0.54 MB (1,000) and 2.68 MB (5,000).

## Event stream: one event per transaction against batches

| Events (lines) | Batch 1 | Batch 100 | Batch 1,000 | Peak memory |
|---|---|---|---|---|
| 10,210 (2.0 MB) | 4.10 s | 0.20 s | 0.14 s | 214 to 215 MB |
| 102,100 (20 MB) | 40.30 s | 2.06 s | 1.48 s | 215 to 219 MB |

- Batches of 100 are about 20 times faster. The configured size is 500, which was not measured.
- Ten times the lines changed peak memory by under 5 MB: memory is bounded.
- Malformed lines, repeats and conflicting repeats were counted exactly as generated.

Supplied sample: 1,250 lines; 1,100 events stored; 149 repeated IDs, all with different content,
kept first and reported; line 111 set aside as malformed.

## Concurrency: 1,000 items from a simulated slow source (typical 20 ms)

| At once | 1 | 2 | 4 | 8 |
|---|---|---|---|---|
| Time | 23.9 s | 11.7 s | 5.8 s | 2.8 s |
| p50 / p95 per item (ms) | 22.7 / 33.2 | 21.9 / 32.3 | 21.6 / 32.4 | 21.2 / 31.2 |

The speed-up is close to the number at once because the source only waits. Rate-limited items
were retried; five malformed documents failed on their own.

## The ten supplied batch queries (`batch.json`)

Measured again on 30 November with the writer in use (Qwen2.5-0.5B), commit `d430a2c`. The
earlier figures, made with SmolLM2, are in `batch_earlier_writer.json`.

| At once | 1 | 2 | 4 | 8 |
|---|---|---|---|---|
| Median of 3 runs | 43.2 s | 38.3 s | 51.0 s | 54.4 s |

- **No reliable gain.** Models take about 36 to 54 s of each run and work one at a time; only the
  simulated 0.5 s waits can overlap. Runs vary widely (one at a time: 40.7 to 51.0 s; four: 36.5 to 69.8 s;
  eight at once: 48.2 to 88.0 s), so the lower median at two is not evidence of a gain.
- Every reply matched its request, with the same reply states at every level.
- With B-04's source broken (`batch_partial_failure.json`), nine finished and B-04 was reported
  as failed. Peak memory 2.2 to 2.4 GiB.
- **Answer quality is poor:** 4 of 10 replies failed the writer checks; B-03 and B-07 state
  something false, B-05 leaves out the limit and B-09 answers something else; B-08 is right;
  B-04 is refused, correctly, because the complaint belongs to another tenant. Nothing was tuned
  on these queries.

## Time and memory complexity

D documents, C passages, d vector size, n events, B batch size, m keyword matches.

| Step | Time | Memory | Note |
|---|---|---|---|
| Full index build | O(text) + C embeddings | O(C·d) | |
| Incremental update | O(D) read and hash + changed embeddings + O(C·d) file rewrite | O(C·d) | Reads everything; embeds only changes |
| Vector search | O(C·d) + O(C log C) | O(C·d) | Exact; grows linearly (6 ms at 1,000, 19 ms at 5,000, with the query embedding) |
| Keyword search | first use of a visible set O(text); then inverted index + O(m log m) | one table per visible set, at most 16 | 2.5 ms to 12.3 ms |
| Permission and version filter | O(D) per query, plus replacement chains | O(D) | Not included in the search timings |
| Response cache | key O(D log D) over document and record versions; get and put O(1) | at most 256 replies | |
| Event reading | O(n log n) | O(B) plus one line of at most 64 KiB | |
| Event replay | O(n) along an index | O(1) | |
| Concurrent runner | O(items) | O(items) results, at most the limit in progress | |

## Limits

- Vectors are embedded in batches, and an update writes the vector file a batch at a time
  (changed on 29 November; the timings above were measured before the change).
- The concurrent runner's time limit stops waiting; a model call on its thread finishes. Since 29
  November the writer itself stops generating after 30 seconds (`[provider] timeout_seconds`),
  and the app stops waiting for a router or judge call after 10 seconds; such a call still
  finishes on its own thread.
- The console answers one request at a time and does not use the runner.
- The slow source is simulated. No real network was used.
