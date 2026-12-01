from ops.recovery_rehearsal import run_rehearsal


def test_synthetic_backup_restores_public_state_and_excludes_later_write():
    result = run_rehearsal()
    assert result["integrity"] == "ok"
    assert result["hashes_match"]
    assert result["problem_status"] == "pending_verification"
    assert result["floor"] == "102#3"
    assert result["withdrawn_floor_hidden"]
    assert result["reputation_before"] == result["reputation_restored"]
    assert result["source_later_visible"]
    assert result["later_write_absent"]
    assert result["recovery_seconds"] >= 0
