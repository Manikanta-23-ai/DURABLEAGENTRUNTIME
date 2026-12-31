def test_audit_log_records_lifecycle_and_denials(tmp_path, monkeypatch):
    db_file = tmp_path / "audit.db"
    monkeypatch.setattr("app.DB_PATH", str(db_file))

    conn = get_conn()
    run_id = start_run(conn, "tenant_a", "req-audit")
    assert read_run(conn, "tenant_b", run_id) is None
    approve_and_execute(conn, "tenant_a", run_id, "reviewer_1")
    run_draft_step(conn, run_id)
    approve_and_execute(conn, "tenant_a", run_id, "reviewer_1")

    actions = [
        r[0]
        for r in conn.execute(
            "SELECT action FROM audit_log WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
    ]
    assert actions == [
        "start_run",
        "read_denied",
        "execute_blocked",
        "draft_checkpoint",
        "approve_execute",
    ]
    conn.close()
    def test_restart_preserves_state_and_audit_trail(tmp_path, monkeypatch):
    db_file = tmp_path / "restart.db"
    monkeypatch.setattr("app.DB_PATH", str(db_file))

    conn = get_conn()
    run_id = start_run(conn, "tenant_a", "req-restart")
    run_draft_step(conn, run_id)
    conn.close()

    # Simulate a fresh process restart reading and approving the checkpointed run.
    conn2 = get_conn()
    row = read_run(conn2, "tenant_a", run_id)
    assert row == (run_id, "PENDING_APPROVAL", "draft", "")

    approve_and_execute(conn2, "tenant_a", run_id, "lead_reviewer")
    final_row = read_run(conn2, "tenant_a", run_id)
    assert final_row == (run_id, "EXECUTED", "draft", "lead_reviewer")

    audit_count = conn2.execute(
        "SELECT COUNT(*) FROM audit_log WHERE run_id = ?",
        (run_id,),
    ).fetchone()[0]
    assert audit_count == 3
    conn2.close()
    def test_cli_lifecycle_and_status(tmp_path, monkeypatch, capsys):
    db_file = tmp_path / "cli.db"
    monkeypatch.setattr("app.DB_PATH", str(db_file))

    from app import main

    assert main(["start", "--tenant", "tenant_a", "--key", "cli-1"]) == 0
    run_id = capsys.readouterr().out.strip().splitlines()[-1]

    assert main(["draft", "--run-id", run_id]) == 0
    assert main(["approve", "--tenant", "tenant_a", "--run-id", run_id, "--approver", "qa_lead"]) == 0
    assert main(["status", "--tenant", "tenant_a", "--run-id", run_id]) == 0

    out = capsys.readouterr().out
    assert "EXECUTED" in out
    assert "qa_lead" in out