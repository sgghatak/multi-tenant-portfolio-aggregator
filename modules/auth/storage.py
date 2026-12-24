from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from modules.crypto import decrypt_legacy_auth_secret, decrypt_secret, encrypt_secret
from modules.db.engine import get_engine, session_scope
from modules.db.models import Base, User, UserAuth


def init_db(engine: Optional[Engine] = None) -> None:
    """Ensure auth tables exist when running in standalone/SQLite test mode."""
    target = engine if engine is not None else get_engine()
    Base.metadata.create_all(target)


def _find_user(session: Session, email: str) -> Optional[User]:
    normalized = (email or "").lower().strip()
    if not normalized:
        return None
    return session.scalar(select(User).where(User.email == normalized))


def _decrypt_totp_for_user(token: str, tenant_id: str) -> str:
    if not token:
        return ""
    val = decrypt_secret(token, tenant_id=tenant_id)
    if val:
        return val
    return decrypt_legacy_auth_secret(token)


def get_user_auth(email: str, *, engine: Optional[Engine] = None) -> Optional[Dict[str, Any]]:
    """Retrieve auth credentials and status for a given email."""
    if not email:
        return None
    normalized_email = email.lower().strip()
    with session_scope(engine=engine) as session:
        user = _find_user(session, normalized_email)
        if user is None:
            return None
        row = session.get(UserAuth, user.id)
        if row is None:
            return None

        totp_secret = _decrypt_totp_for_user(row.totp_secret_enc or "", user.tenant_id)
        backup_codes = json.loads(row.backup_codes_json or "[]")
        return {
            "email": user.email,
            "user_id": user.id,
            "tenant_id": user.tenant_id,
            "totp_secret": totp_secret,
            "is_totp_enabled": bool(row.is_totp_enabled),
            "backup_codes": backup_codes,
            "failed_attempts": int(row.failed_attempts or 0),
            "lockout_until": float(row.lockout_until or 0.0),
            "created_at": float(row.created_at or 0.0),
            "last_login_at": float(row.last_login_at or 0.0),
        }


def save_totp_setup(
    email: str,
    secret: str,
    hashed_backup_codes: List[str],
    *,
    engine: Optional[Engine] = None,
) -> None:
    """Save initial or refreshed TOTP secret (HKDF tenant-encrypted) and backup codes."""
    normalized_email = email.lower().strip()
    now = time.time()
    with session_scope(engine=engine) as session:
        user = _find_user(session, normalized_email)
        if user is None:
            raise ValueError(f"Cannot save TOTP setup: user {normalized_email} does not exist.")
        enc_secret = encrypt_secret(secret, tenant_id=user.tenant_id)
        codes_json = json.dumps(hashed_backup_codes)
        row = session.get(UserAuth, user.id)
        if row is None:
            session.add(
                UserAuth(
                    user_id=user.id,
                    totp_secret_enc=enc_secret,
                    is_totp_enabled=False,
                    backup_codes_json=codes_json,
                    failed_attempts=0,
                    lockout_until=0.0,
                    created_at=now,
                    last_login_at=0.0,
                )
            )
        else:
            row.totp_secret_enc = enc_secret
            row.backup_codes_json = codes_json
            row.is_totp_enabled = False


def activate_totp(email: str, *, engine: Optional[Engine] = None) -> None:
    """Mark TOTP as verified and enabled."""
    with session_scope(engine=engine) as session:
        user = _find_user(session, email)
        if user is None:
            return
        row = session.get(UserAuth, user.id)
        if row is not None:
            row.is_totp_enabled = True
            row.failed_attempts = 0
            row.lockout_until = 0.0


def record_failed_attempt(
    email: str,
    max_attempts: int = 5,
    lockout_seconds: int = 600,
    *,
    engine: Optional[Engine] = None,
) -> bool:
    """Record failed TOTP attempt; returns True if user is now locked out."""
    now = time.time()
    with session_scope(engine=engine) as session:
        user = _find_user(session, email)
        if user is None:
            return False
        row = session.get(UserAuth, user.id)
        if row is None:
            return False
        attempts = int(row.failed_attempts or 0) + 1
        row.failed_attempts = attempts
        row.lockout_until = (now + lockout_seconds) if attempts >= max_attempts else 0.0
        return attempts >= max_attempts


def record_success_login(email: str, *, engine: Optional[Engine] = None) -> None:
    """Reset failed attempts and update last login time."""
    now = time.time()
    with session_scope(engine=engine) as session:
        user = _find_user(session, email)
        if user is None:
            return
        row = session.get(UserAuth, user.id)
        if row is not None:
            row.failed_attempts = 0
            row.lockout_until = 0.0
            row.last_login_at = now


def consume_backup_code(
    email: str,
    code_plain: str,
    *,
    engine: Optional[Engine] = None,
) -> bool:
    """Verify and consume one emergency backup code."""
    from modules.auth.totp import verify_backup_code

    auth = get_user_auth(email, engine=engine)
    if not auth:
        return False
    ok, updated = verify_backup_code(code_plain, auth["backup_codes"])
    if not ok:
        return False

    with session_scope(engine=engine) as session:
        user = _find_user(session, email)
        if user is not None:
            row = session.get(UserAuth, user.id)
            if row is not None:
                row.backup_codes_json = json.dumps(updated)
                row.failed_attempts = 0
                row.lockout_until = 0.0
                row.last_login_at = time.time()
    return True
