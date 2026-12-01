from ops.rollback_rehearsal import _readiness, run_rehearsal


def test_passing_all_synthetic_checks_never_authorizes_real_rollback():
    checks = {'effective_field_missing': False, 'image_hidden': True,
              'restricted_api_hidden': True, 'restricted_html_hidden': True,
              'restricted_quote_hidden': True, 'restricted_attachment_hidden': True}
    result = _readiness(checks)
    assert result['legacy_sample_checks_passed'] is True
    assert result['rollback_ready'] is False
    assert result['readiness_scope'] == 'synthetic_only_never_authorizes_rollback'
    assert _readiness({**checks, 'restricted_quote_hidden': False})['legacy_sample_checks_passed'] is False


def test_synthetic_recovery_reconciles_withdrawal_and_detects_old_version_mismatch():
    result = run_rehearsal()
    assert result['snapshot_integrity'] == 'ok'
    assert result['snapshot_hash_matches_restored']
    assert result['problem_status'] == 'pending_verification'
    assert result['snapshot_image_visible']
    assert result['image_hash_matches']
    assert result['source_image_hidden_after_snapshot']
    assert result['source_later_reply_visible']
    assert result['snapshot_loses_later_reply']
    assert result['snapshot_would_reexpose_withdrawn_image']
    assert result['reconciled_image_hidden']
    assert result['older_version_image_hidden']
    assert result['older_version_net_points'] == result['current_net_points'] == 9
    assert result['current_original_points'] == result['older_version_original_points'] == -3
    assert result['current_effective_points'] == -1
    assert result['older_version_effective_field_missing']
    assert result['older_version_page_omits_adjusted_value']
    assert result['older_version_page_displays_original']
    assert result['current_restricted_api_hidden']
    assert result['current_restricted_html_hidden']
    assert result['current_restricted_quote_hidden']
    assert result['current_restricted_attachment_hidden']
    assert result['older_restricted_api_hidden'] is False
    assert result['older_restricted_html_hidden'] is False
    assert result['older_restricted_quote_hidden'] is False
    assert result['older_restricted_attachment_hidden'] is False
    assert result['legacy_sample_checks_passed'] is False
    assert result['readiness_scope'] == 'synthetic_only_never_authorizes_rollback'
    assert result['restored_source_problem'] == 'Q-A'
    assert result['older_problem_status'] == 'pending_verification'
    assert result['rollback_ready'] is False
    assert result['older_code_revision'].startswith('f11716c')
    assert result['elapsed_seconds'] >= 0
