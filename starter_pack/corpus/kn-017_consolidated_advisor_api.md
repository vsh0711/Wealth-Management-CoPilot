---
doc_id: KN-017
title: Consolidated advisor API
domain: Platform
status: active
effective_date: 2026-10-30
acl: internal
---

# Consolidated advisor API

Read advisor customer information through GET /api/v1/clients/{client_id}/profile?include=kyc_status, with authorization scope client:read. The response contains client_id, profile_status, kyc_status, last_verified_utc and data_version. Do not create a new endpoint for every UI action; preserve reusable domain contracts. KYC status access is audited; client IDs must match the authorized tenancy.
