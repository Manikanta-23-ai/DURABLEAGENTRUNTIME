# DurableOps Agent Runtime

![CI](https://github.com/Manikanta-23-ai/DURABLEAGENTRUNTIME/actions/workflows/ci.yml/badge.svg)

A minimal, deterministic, multi-tenant AI workflow runtime built with **Python** and **SQLite** to enforce four core production invariants without external infrastructure:

- **Idempotent Run Creation** — `UNIQUE(tenant_id, request_key)` prevents duplicate runs on retries while allowing different tenants to reuse the same key safely.
- **Fail-Closed Tenant Isolation** — Reads and mutations require a matching `tenant_id`; cross-tenant access returns `None` and blocks execution.
- **Checkpoint-and-Resume** — Completed steps (`draft`) are persisted so re-running a step skips redundant work.
- **Explicit Pre-Execution Approval Gate** — `approve_and_execute` refuses to execute until the `draft` checkpoint is recorded.

## Quickstart

```bash
python app.py
python -m pytest -v