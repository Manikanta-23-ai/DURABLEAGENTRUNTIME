import sqlite3
import uuid

DB_PATH = "durableops.db"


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
    conn.commit()
    return conn


def start_run(conn: sqlite3.Connection, tenant_id: str, request_key: str) -> str:
    row = conn.execute(
        "SELECT run_id FROM runs WHERE tenant_id = ? AND request_key = ?",
        (tenant_id, request_key),
    ).fetchone()
    if row:
        print(f"[DEDUP] Reusing run {row[0]} for {tenant_id}")
        return row[0]

    run_id = str(uuid.uuid4())[:8]
    conn.execute(
        "INSERT INTO runs (run_id, tenant_id, request_key, status) VALUES (?, ?, ?, 'RUNNING')",
        (run_id, tenant_id, request_key),
    )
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
        return None
    return row


def run_draft_step(conn: sqlite3.Connection, run_id: str) -> None:
    row = conn.execute("SELECT step_done FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if row and row[0] == "draft":
        print(f"[SKIP] Draft already checkpointed for {run_id}")
        return

    print(f"[WORK] Drafting response for {run_id}...")
    conn.execute(
        "UPDATE runs SET step_done = 'draft', status = 'PENDING_APPROVAL' WHERE run_id = ?",
        (run_id,),
    )
    conn.commit()


def approve_and_execute(conn: sqlite3.Connection, tenant_id: str, run_id: str, approver: str) -> None:
    row = read_run(conn, tenant_id, run_id)
    if not row:
        return
    _, _, step_done, _ = row
    if step_done != "draft":
        print(f"[BLOCKED] Cannot execute {run_id} before draft checkpoint")
        return

    conn.execute(
        """
        UPDATE runs
        SET status = 'EXECUTED', approved_by = ?
        WHERE run_id = ? AND tenant_id = ?
        """,
        (approver, run_id, tenant_id),
    )
    conn.commit()
    print(f"[EXECUTED] {run_id} approved by {approver}")


if __name__ == "__main__":
    conn = get_conn()
    r1 = start_run(conn, "tenant_a", "order-100")
    r2 = start_run(conn, "tenant_a", "order-100")
    assert r1 == r2

    assert read_run(conn, "tenant_b", r1) is None

    run_draft_step(conn, r1)
    run_draft_step(conn, r1)

    approve_and_execute(conn, "tenant_a", r1, approver="lead_reviewer")
    conn.close()