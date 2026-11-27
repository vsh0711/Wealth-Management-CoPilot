---
doc_id: KN-030
title: Sample service level metrics
domain: Platform
status: active
effective_date: 2026-10-10
acl: internal
---

# Sample service level metrics

The import pipeline target for a 10k-event synthetic batch is p95 1.5 seconds for query requests, with index-building performance benchmarked separately. A 429 should not increase retry count without bound. Trace every request with trace_id, model_id, retriever_name, input_tokens, output_tokens, latency_ms, source_versions and fallback_reason. These are internal demo objectives, not service commitments.
