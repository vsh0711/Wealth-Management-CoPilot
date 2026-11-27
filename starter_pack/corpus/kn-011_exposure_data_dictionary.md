---
doc_id: KN-011
title: Exposure data dictionary
domain: Trading
status: active
effective_date: 2026-08-01
acl: internal
---

# Exposure data dictionary

gross_exposure_inr is sum of absolute signed position notionals; net_exposure_inr is sum of signed position notionals; eod_exposure_inr is a closing snapshot, not an intraday limit. Use INR for notionals and decimal returns for mathematical computation; display percentage units. Gross overnight carry utilization = abs(overnight_notional_inr) / pod_capital_inr. Positions may be pending and must be filtered by status.
