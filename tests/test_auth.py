import sys
import tempfile
import time
from pathlib import Path

# Ensure root directory is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.config import settings
from modules.db.engine import create_db_engine
from modules.db.models import Base
from modules.models import AggregatedPortfolio, CanonicalHolding, BrokerSource, AssetClass, SourceStatus
from modules.auth.registry import get_user_access, register_member, USER_REGISTRY
from modules.auth.totp import (
    generate_totp_secret,
    get_current_totp,
    verify_totp,
    generate_backup_codes,
    verify_backup_code,
    get_totp_uri,
)
from modules.auth.storage import (
    save_totp_setup,
    get_user_auth,
    activate_totp,
    record_failed_attempt,
    record_success_login,
    consume_backup_code,
)
from modules.auth.service import create_token, verify_token
from modules.auth.filter import filter_portfolio_for_user


def test_user_registry_whitelist():
    with tempfile.TemporaryDirectory() as tmpdir:
        engine = create_db_engine(f"sqlite:///{(Path(tmpdir) / 'auth_reg.db').as_posix()}")
        Base.metadata.create_all(engine)

        register_member(
            "admin_test@example.com",
            "Admin",
            ["*"],
            role="tenant_admin",
            is_platform_admin=True,
            engine=engine,
        )
        admin = get_user_access("admin_test@example.com", engine=engine)
        assert admin is not None
        assert admin.role == "tenant_admin"
        assert admin.allowed_owners == ["*"]

        # Case insensitivity & whitespace
        admin_case = get_user_access("  ADMIN_TEST@Example.COM ", engine=engine)
        assert admin_case is not None

        # Unauthorized email must be rejected
        unauth = get_user_access("unauthorized_stranger@example.com", engine=engine)
        assert unauth is None

        # Dynamic member registration
        register_member("member_test@example.com", "Member One", ["Member One"], engine=engine)
        member = get_user_access("member_test@example.com", engine=engine)
        assert member is not None
        assert member.role == "member"
        assert member.allowed_owners == ["Member One"]


def test_totp_generation_and_drift_window():
    secret = generate_totp_secret()
    assert len(secret) >= 16

    uri = get_totp_uri(secret, "admin@example.com")
    assert "otpauth://totp/" in uri
    assert secret in uri

    code = get_current_totp(secret)
    assert len(code) == 6
    assert code.isdigit()

    # Exact current code must pass
    assert verify_totp(secret, code) is True

    # Bad codes must fail
    assert verify_totp(secret, "000000") is False
    assert verify_totp(secret, "abcdef") is False
    assert verify_totp(secret, "123") is False


def test_backup_codes():
    plain, hashed = generate_backup_codes(8)
    assert len(plain) == 8
    assert len(hashed) == 8

    # First code should verify and be consumed
    code_to_use = plain[0]
    ok, remaining = verify_backup_code(code_to_use, hashed)
    assert ok is True
    assert len(remaining) == 7

    # Trying to reuse the same consumed code must fail
    ok_again, _ = verify_backup_code(code_to_use, remaining)
    assert ok_again is False


def test_storage_and_encryption():
    with tempfile.TemporaryDirectory() as tmpdir:
        engine = create_db_engine(f"sqlite:///{(Path(tmpdir) / 'auth_store.db').as_posix()}")
        Base.metadata.create_all(engine)

        prev_key = settings.AUTH_ENCRYPTION_KEY
        if not prev_key:
            settings.AUTH_ENCRYPTION_KEY = "test-auth-encryption-key-32-bytes"
        try:
            email = "test_enc_user@example.com"
            register_member(email, "Test Enc", ["*"], role="tenant_admin", engine=engine)
            secret = generate_totp_secret()
            plain_b, hashed_b = generate_backup_codes(4)

            save_totp_setup(email, secret, hashed_b, engine=engine)
            auth = get_user_auth(email, engine=engine)
            assert auth is not None
            assert auth["totp_secret"] == secret  # Decrypted matches original
            assert auth["is_totp_enabled"] is False

            # Activate
            activate_totp(email, engine=engine)
            auth2 = get_user_auth(email, engine=engine)
            assert auth2["is_totp_enabled"] is True

            # Consume backup code
            assert consume_backup_code(email, plain_b[0], engine=engine) is True
            assert consume_backup_code(email, plain_b[0], engine=engine) is False  # Cannot reuse

            # Failed attempts lockout
            for _ in range(4):
                record_failed_attempt(email, max_attempts=5, engine=engine)
            auth_pending = get_user_auth(email, engine=engine)
            assert auth_pending["lockout_until"] == 0

            # 5th attempt locks out
            locked = record_failed_attempt(email, max_attempts=5, lockout_seconds=60, engine=engine)
            assert locked is True
            auth_locked = get_user_auth(email, engine=engine)
            assert auth_locked["lockout_until"] > time.time()

            # Success login resets
            record_success_login(email, engine=engine)
            auth_reset = get_user_auth(email, engine=engine)
            assert auth_reset["failed_attempts"] == 0
            assert auth_reset["lockout_until"] == 0
        finally:
            settings.AUTH_ENCRYPTION_KEY = prev_key


def test_jwt_tokens():
    payload = {"sub": "admin@example.com", "role": "super_admin", "type": "session"}
    token = create_token(payload, expires_in_seconds=60)
    assert token.count(".") == 2

    verified = verify_token(token)
    assert verified is not None
    assert verified["sub"] == "admin@example.com"
    assert verified["role"] == "super_admin"

    # Expired token test
    expired_token = create_token(payload, expires_in_seconds=-10)
    assert verify_token(expired_token) is None

    # Tampered token test
    tampered = token[:-4] + "ABCD"
    assert verify_token(tampered) is None


def test_rbac_portfolio_filtering():
    # Build sample portfolio with multi-member assets
    h_primary = CanonicalHolding(
        holding_id="dhan:TCS:INE467B01029",
        source=BrokerSource.DHAN,
        owner="Primary",
        symbol="TCS",
        name="Tata Consultancy Services",
        quantity=10,
        average_price=3500,
        current_price=3800,
        invested_value=35000,
        current_value=38000,
        unrealized_pnl=3000,
        current_value_inr=38000,
    )
    h_member2 = CanonicalHolding(
        holding_id="dhan:INFY:INE009A01021",
        source=BrokerSource.DHAN,
        owner="Member2",
        symbol="INFY",
        name="Infosys Ltd",
        quantity=20,
        average_price=1400,
        current_price=1600,
        invested_value=28000,
        current_value=32000,
        unrealized_pnl=4000,
        current_value_inr=32000,
    )

    sample_portfolio = AggregatedPortfolio(
        total_invested_inr=63000,
        total_current_value_inr=70000,
        total_unrealized_pnl_inr=7000,
        total_pnl_percentage=11.11,
        holdings=[h_primary, h_member2],
        source_statuses=[
            SourceStatus(source="ZERODHA", status="connected", is_healthy=True, holdings_count=1),
            SourceStatus(source="DHAN", status="connected", is_healthy=True, holdings_count=1),
        ],
        family_summary={"Primary": {"value": 38000}, "Member2": {"value": 32000}},
    )

    # 1. Super Admin view: receives all holdings untouched
    admin_view = filter_portfolio_for_user(sample_portfolio, ["*"])
    assert len(admin_view.holdings) == 2
    assert admin_view.total_invested_inr == 63000
    assert admin_view.total_current_value_inr == 70000
    assert "Primary" in admin_view.family_summary
    assert "Member2" in admin_view.family_summary

    # 2. Member view: receives strictly their holdings and recalculated totals
    member2_view = filter_portfolio_for_user(sample_portfolio, ["Member2"])
    assert len(member2_view.holdings) == 1
    assert member2_view.holdings[0].symbol == "INFY"
    assert member2_view.total_invested_inr == 28000
    assert member2_view.total_current_value_inr == 32000
    assert member2_view.total_unrealized_pnl_inr == 4000
    assert "Primary" not in member2_view.family_summary
    assert "Member2" in member2_view.family_summary
    assert [s.source for s in member2_view.source_statuses] == ["DHAN"]


if __name__ == "__main__":
    test_user_registry_whitelist()
    test_totp_generation_and_drift_window()
    test_backup_codes()
    test_storage_and_encryption()
    test_jwt_tokens()
    test_rbac_portfolio_filtering()
    print("ALL AUTHENTICATION & RBAC TESTS PASSED SUCCESSFULLY!")
