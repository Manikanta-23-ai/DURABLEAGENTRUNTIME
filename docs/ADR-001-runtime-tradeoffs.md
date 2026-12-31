# ADR-001: Local-First SQLite Runtime and PostgreSQL Upgrade Path

- Status: Accepted
- Context: DurableOps Agent Runtime (`DURABLEAGENTRUNTIME`)

## Decision

Use Python's built-in `sqlite3` module as the v1 persistence layer for multi-tenant workflow runs (`runs`) and immutable state transitions (`audit_log`), enforcing:

1. Idempotent run creation via `UNIQUE(tenant_id, request_key)`.
2. Fail-closed tenant scoping on reads and mutations (`tenant_id` required in queries).
3. Checkpoint-and-resume (`step_done = 'draft'`) across connection/process restarts.
4. Explicit approval gating (`PENDING_APPROVAL` -> `EXECUTED` with `approved_by`).

## Trade-offs

- **Pros:** Zero external services or Docker cost, fast local `pytest` runs, single-file durability across restarts.
- **Cons:** File-level write locking limits high-concurrency multi-worker throughput; no database-enforced Row-Level Security (RLS).

## Upgrade Path to PostgreSQL

- Replace `UNIQUE(tenant_id, request_key)` handling with atomic `INSERT ... ON CONFLICT DO NOTHING` / transactional upserts.
- Claim queued work with `FOR UPDATE SKIP LOCKED` across worker replicas.
- Layer PostgreSQL RLS policies alongside application-level `tenant_id` predicates.