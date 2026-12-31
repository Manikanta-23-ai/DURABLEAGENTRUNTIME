from app import approve_and_execute, get_conn, read_run, run_draft_step, start_run


def test_core_invariants(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"
    monkeypatch.setattr("app.DB_PATH", str(db_file))

    conn = get_conn()
    r1 = start_run(conn, "tenant_a", "req-1")
    r2 = start_run(conn, "tenant_a", "req-1")
    assert r1 == r2

    assert read_run(conn, "tenant_b", r1) is None

    run_draft_step(conn, r1)
    run_draft_step(conn, r1)
    row = read_run(conn, "tenant_a", r1)
    assert row[1] == "PENDING_APPROVAL"

    approve_and_execute(conn, "tenant_a", r1, "reviewer_1")
    row = read_run(conn, "tenant_a", r1)
    assert row[1] == "EXECUTED"
    assert row[3] == "reviewer_1"
    conn.close()