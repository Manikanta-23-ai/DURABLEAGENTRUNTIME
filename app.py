from datetime import datetime, timezone
import sqlite3
import uuid

DB_PATH = "durableops.db"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS runs (
            run_id TEXT PRIMARY KEY,
            tenant_id TEXT NOT NULL,
            request_key TEXT NOT NULL,
            step_done TEXT DEFAULT '',
            status TEXT DEFAULT 'NEW',
            approved_by TEXT DEFAULT '',
            UNIQUE(tenant_id, request_key)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            tenant_id TEXT NOT NULL,
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            from_status TEXT NOT NULL,
            to_status TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def log_event(
    conn: sqlite3.Connection,
    run_id: str,
    tenant_id: str,
    actor: str,
    action: str,
    from_status: str,
    to_status: str,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_log (run_id, tenant_id, actor, action, from_status, to_status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (run_id, tenant_id, actor, action, from_status, to_status, _now_iso()),
    )


def start_run(conn: sqlite3.Connection, tenant_id: str, request_key: str) -> str:
    row = conn.execute(
        "SELECT run_id, status FROM runs WHERE tenant_id = ? AND request_key = ?",
        (tenant_id, request_key),
    ).fetchone()
    if row:
        print(f"[DEDUP] Reusing run {row[0]} for {tenant_id}")
        log_event(conn, row[0], tenant_id, "system", "dedup_hit", row[1], row[1])
        conn.commit()
        return row[0]

    run_id = str(uuid.uuid4())[:8]
    conn.execute(
        "INSERT INTO runs (run_id, tenant_id, request_key, status) VALUES (?, ?, ?, 'RUNNING')",
        (run_id, tenant_id, request_key),
    )
    log_event(conn, run_id, tenant_id, "system", "start_run", "NEW", "RUNNING")
    conn.commit()
    print(f"[NEW] Created run {run_id} for {tenant_id}")
    return run_id


def read_run(conn: sqlite3.Connection, tenant_id: str, run_id: str):
    row = conn.execute(
        "SELECT run_id, status, step_done, approved_by FROM runs WHERE tenant_id = ? AND run_id = ?",
        (tenant_id, run_id),
    ).fetchone()
    if not row:
        print(f"[DENIED] {tenant_id} cannot access {run_id}")
        log_event(conn, run_id, tenant_id, tenant_id, "read_denied", "UNKNOWN", "UNKNOWN")
        conn.commit()
        return None
    return row


def run_draft_step(conn: sqlite3.Connection, run_id: str) -> None:
    row = conn.execute(
        "SELECT tenant_id, step_done, status FROM runs WHERE run_id = ?",
        (run_id,),
    ).fetchone()
    if not row:
        return
    tenant_id, step_done, status = row
    if step_done == "draft":
        print(f"[SKIP] Draft already checkpointed for {run_id}")
        log_event(conn, run_id, tenant_id, "worker", "draft_skip", status, status)
        conn.commit()
        return

    print(f"[WORK] Drafting response for {run_id}...")
    conn.execute(
        "UPDATE runs SET step_done = 'draft', status = 'PENDING_APPROVAL' WHERE run_id = ?",
        (run_id,),
    )
    log_event(conn, run_id, tenant_id, "worker", "draft_checkpoint", status, "PENDING_APPROVAL")
    conn.commit()


def approve_and_execute(conn: sqlite3.Connection, tenant_id: str, run_id: str, approver: str) -> None:
    row = read_run(conn, tenant_id, run_id)
    if not row:
        return
    _, status, step_done, _ = row
    if step_done != "draft":
        print(f"[BLOCKED] Cannot execute {run_id} before draft checkpoint")
        log_event(conn, run_id, tenant_id, approver, "execute_blocked", status, status)
        conn.commit()
        return

    conn.execute(
        """
        UPDATE runs
        SET status = 'EXECUTED', approved_by = ?
        WHERE run_id = ? AND tenant_id = ?
        """,
        (approver, run_id, tenant_id),
    )
    log_event(conn, run_id, tenant_id, approver, "approve_execute", status, "EXECUTED")
    conn.commit()
    print(f"[EXECUTED] {run_id} approved by {approver}")

if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        raise SystemExit(main())

    conn = get_conn()
    r1 = start_run(conn, "tenant_a", "order-100")
    r2 = start_run(conn, "tenant_a", "order-100")
    assert r1 == r2

    assert read_run(conn, "tenant_b", r1) is None

    run_draft_step(conn, r1)
    run_draft_step(conn, r1)

    approve_and_execute(conn, "tenant_a", r1, approver="lead_reviewer")
    conn.close()
    def _build_parser():
    import argparse

    parser = argparse.ArgumentParser(description="DurableOps runtime CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_start = sub.add_parser("start")
    p_start.add_argument("--tenant", required=True)
    p_start.add_argument("--key", required=True)

    p_draft = sub.add_parser("draft")
    p_draft.add_argument("--run-id", required=True)

    p_approve = sub.add_parser("approve")
    p_approve.add_argument("--tenant", required=True)
    p_approve.add_argument("--run-id", required=True)
    p_approve.add_argument("--approver", required=True)

    p_status = sub.add_parser("status")
    p_status.add_argument("--tenant", required=True)
    p_status.add_argument("--run-id", required=True)
    p_audit = sub.add_parser("audit")
    p_audit.add_argument("--tenant", required=True)
    p_audit.add_argument("--run-id", required=True)
    return parser


def main(argv=None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    conn = get_conn()
    try:
        if args.cmd == "start":
            run_id = start_run(conn, args.tenant, args.key)
            print(run_id)
        elif args.cmd == "draft":
            run_draft_step(conn, args.run_id)
        elif args.cmd == "approve":
            approve_and_execute(conn, args.tenant, args.run_id, args.approver)
        elif args.cmd == "status":
            row = read_run(conn, args.tenant, args.run_id)
            print(row)
        return 0
    finally:
        conn.close()