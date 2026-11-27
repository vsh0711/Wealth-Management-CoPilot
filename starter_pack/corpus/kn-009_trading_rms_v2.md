---
doc_id: KN-009
title: Trading RMS v2
domain: Trading
status: active
effective_date: 2026-11-01
acl: internal
---

# Trading RMS v2

Synthetic trading RMS v2: intraday daily drawdown hard-stop activates if day_pnl_pct <= -0.40% of start-of-day pod capital; overnight gross carry must not exceed 1.00% of pod capital; strategy-level quarterly return <= -2.00% triggers review and suspension before the next live session. The hard-stop creates a proposed no-trade alert, not an automatic executed order in this exercise. Risk officer approval is required to resume. Defined threshold equality is a breach for drawdown and quarterly return; overnight carry is a breach only when exposure > 1.00%.
