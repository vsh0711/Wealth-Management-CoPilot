---
doc_id: KN-023
title: AI runtime budgets
domain: Platform
status: active
effective_date: 2026-11-10
acl: internal
---

# AI runtime budgets

Demo AI service has configurable context budget default 4,096 input tokens, response budget default 512 output tokens, at most 2 retrieval iterations and 6 agent steps. Input size control must preserve citation-supporting evidence and high-priority instructions. Model use, token estimates, cached tokens and actual provider usage must be logged separately. Unknown pricing cannot be represented as zero real cost.
