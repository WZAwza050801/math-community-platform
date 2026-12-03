"""_password_ok defensive hardening: malformed stored hash formats fail closed."""
from site_app import pilot_mail, writes
from site_app.db import hash_password


def test_scrypt_format_matches_and_mismatches():
    stored = pilot_mail.password_hash("correct-horse-battery")
    assert writes._password_ok("correct-horse-battery", stored) is True
    assert writes._password_ok("wrong-password", stored) is False


def test_legacy_salt_digest_matches_and_mismatches():
    stored = hash_password("legacy-password", "legacy-salt")
    assert writes._password_ok("legacy-password", stored) is True
    assert writes._password_ok("wrong-password", stored) is False


def test_malformed_stored_formats_return_false_without_raising():
    # The HX synthetic sentinel 'disabled-no-password-login' previously raised
    # ValueError inside _password_ok (HTTP 500 in the export re-auth path).
    for stored in ("disabled-no-password-login", "", "no-separator", "$", "salt$", "$digest"):
        assert writes._password_ok("whatever-password", stored) is False
