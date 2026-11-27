---
doc_id: KN-026
title: Batch import latency playbook
domain: Platform
status: active
effective_date: 2026-09-30
acl: internal
---

# Batch import latency playbook

Common import bottlenecks are serial network reads, repeated database connections, single-record inserts and duplicate embedding requests. Prefer streaming input, bounded asynchronous I/O, connection pooling, content hashes, batch writes and retry with checkpointing. CPU-bound parsing cannot block the FastAPI event loop. Measure p50, p95, throughput, memory peak, failed rows, number of requests and bytes read.
