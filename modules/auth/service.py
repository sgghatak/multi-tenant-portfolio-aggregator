import json
import time
import hmac
import hashlib
import base64
import urllib.request
import urllib.error
from typing import Optional, Dict, Any, Tuple
from sqlalchemy import Engine
from modules.config import settings
from modules.auth.invites import accept_invitation_on_login
from modules.auth.registry import get_user_access, UserProfile
from modules.auth.storage import (
    get_user_auth,
    save_totp_setup,
    activate_totp,
    record_failed_attempt,
    record_success_login,
    consume_backup_code,
)
from modules.auth.totp import (
    generate_totp_secret,
    get_totp_uri,
    verify_totp,
    generate_backup_codes,
)


def _b64encode_url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("utf-8").replace("=", "")


def _b64decode_url(s: str) -> bytes:
    padding = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s + padding)


def create_token(payload: Dict[str, Any], expires_in_seconds: int = 86400) -> str:
    """Issue an RFC 7519 compliant HMAC-SHA256 JWT."""
    header = {"alg": "HS256", "typ": "JWT"}
    body = dict(payload)
    now = int(time.time())
    body.setdefault("iat", now)
    body.setdefault("exp", now + expires_in_seconds)

    header_b64 = _b64encode_url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64encode_url(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")

    sig = hmac.new(settings.AUTH_JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
    sig_b64 = _b64encode_url(sig)
    return f"{header_b64}.{payload_b64}.{sig_b64}"


def verify_token(token: str) -> Optional[Dict[str, Any]]:
    """Verify signature and expiration of JWT token."""
    if not token or "." not in token:
        return None
    parts = token.split(".")
    if len(parts) != 3:
        return None

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")
    expected_sig = hmac.new(settings.AUTH_JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()

    try:
        provided_sig = _b64decode_url(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None

        payload_bytes = _b64decode_url(payload_b64)
        payload = json.loads(payload_bytes.decode("utf-8"))

        now = int(time.time())
        if payload.get("exp", 0) < now:
            return None  # Expired
        return payload
    except Exception:
        return None


def verify_google_id_token(
    id_token: str,
    invite_token: Optional[str] = None,
    *,
    engine: Optional[Engine] = None,
) -> Tuple[bool, Optional[Dict[str, Any]], str]:
    """
    Verify Google OAuth2 ID Token using Google tokeninfo endpoint.
    Checks token validity, aud == GOOGLE_CLIENT_ID, email_verified, and
    authorizes existing DB users or valid invite-only onboarding tokens.
    """
    if not id_token:
        return False, None, "Missing Google credential token"

    url = f"https://oauth2.googleapis.com/tokeninfo?id_token={urllib.parse.quote(id_token)}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "PortfolioAggregator/1.0"})
        with urllib.request.urlopen(req, timeout=8) as response:
            if response.status != 200:
                return False, None, f"Google token verification failed with status {response.status}"
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return False, None, f"Invalid Google token ({e.code})"
    except Exception as e:
        return False, None, f"Error communicating with Google auth server: {str(e)}"

    # Validate Audience
    aud = data.get("aud")
    if settings.GOOGLE_CLIENT_ID and aud != settings.GOOGLE_CLIENT_ID:
        return False, None, f"Google token audience mismatch (expected {settings.GOOGLE_CLIENT_ID}, got {aud})"

    # Validate Email Verified
    email = data.get("email", "").lower().strip()
    email_verified = data.get("email_verified")
    if not email or str(email_verified).lower() not in ("true", "1"):
        return False, None, "Google email is not verified"

    # Check DB user access or invite-only onboarding redemption
    user_access = get_user_access(email, engine=engine)
    if not user_access:
        display_hint = data.get("name") or email.split("@")[0].title()
        user_access = accept_invitation_on_login(
            email=email,
            display_name=display_hint,
            invite_token=invite_token,
            engine=engine,
        )
    if not user_access:
        return False, None, f"Access denied: {email} requires an active account or valid invitation."

    user_info = {
        "user_id": user_access.user_id,
        "tenant_id": user_access.tenant_id,
        "email": email,
        "name": user_access.name or data.get("name") or email.split("@")[0],
        "picture": data.get("picture", ""),
        "role": user_access.role,
        "is_platform_admin": bool(user_access.is_platform_admin),
        "allowed_member_ids": user_access.allowed_member_ids,
        "allowed_owners": user_access.allowed_owners,
    }
    return True, user_info, ""


def process_google_login(
    id_token: str,
    invite_token: Optional[str] = None,
    *,
    engine: Optional[Engine] = None,
) -> Dict[str, Any]:
    """
    Step 1 of Authentication:
    Validate Google login (or redeem invitation), then check 2FA status.
    """
    ok, user_info, err = verify_google_id_token(id_token, invite_token=invite_token, engine=engine)
    if not ok or not user_info:
        return {"success": False, "error": err}

    email = user_info["email"]
    auth_data = get_user_auth(email, engine=engine)
    now = time.time()

    # Check lockout
    if auth_data and auth_data.get("lockout_until", 0) > now:
        remaining = int(auth_data["lockout_until"] - now)
        return {
            "success": False,
            "error": f"Account temporarily locked due to too many failed 2FA attempts. Try again in {remaining} seconds.",
        }

    # Case A: User has not setup TOTP yet -> Initiate enrollment
    if not auth_data or not auth_data.get("is_totp_enabled"):
        new_secret = generate_totp_secret()
        plain_backup, hashed_backup = generate_backup_codes(8)
        save_totp_setup(email, new_secret, hashed_backup, engine=engine)

        pre_auth_token = create_token({
            "sub": email,
            "type": "pre_auth",
            "stage": "setup_required",
            "user_info": user_info,
        }, expires_in_seconds=600)

        totp_uri = get_totp_uri(new_secret, email, issuer="PortfolioAggregator")

        return {
            "success": True,
            "status": "SETUP_REQUIRED",
            "pre_auth_token": pre_auth_token,
            "email": email,
            "name": user_info["name"],
            "secret": new_secret,
            "totp_uri": totp_uri,
            "backup_codes": plain_backup,
        }

    # Case B: User already enrolled -> Require 6-digit TOTP
    pre_auth_token = create_token({
        "sub": email,
        "type": "pre_auth",
        "stage": "verify_required",
        "user_info": user_info,
    }, expires_in_seconds=300)

    return {
        "success": True,
        "status": "TOTP_REQUIRED",
        "pre_auth_token": pre_auth_token,
        "email": email,
        "name": user_info["name"],
    }


def _build_session_response(email: str, user_info: Dict[str, Any]) -> Dict[str, Any]:
    """Issue a tenant-scoped session JWT and normalized user payload."""
    tenant_id = user_info.get("tenant_id") or settings.DEFAULT_TENANT_ID
    user_payload = {
        "user_id": user_info.get("user_id", ""),
        "tenant_id": tenant_id,
        "email": email,
        "name": user_info.get("name", "User"),
        "picture": user_info.get("picture", ""),
        "role": user_info.get("role", "member"),
        "is_platform_admin": bool(user_info.get("is_platform_admin", False)),
        "allowed_member_ids": user_info.get("allowed_member_ids", ["*"]),
        "allowed_owners": user_info.get("allowed_owners", ["*"]),
    }
    session_token = create_token({
        "sub": email,
        "user_id": user_payload["user_id"],
        "tenant_id": tenant_id,
        "name": user_payload["name"],
        "picture": user_payload["picture"],
        "role": user_payload["role"],
        "is_platform_admin": user_payload["is_platform_admin"],
        "allowed_member_ids": user_payload["allowed_member_ids"],
        "allowed_owners": user_payload["allowed_owners"],
        "type": "session",
    }, expires_in_seconds=86400)
    return {
        "success": True,
        "session_token": session_token,
        "user": user_payload,
    }


def complete_totp_verification(
    pre_auth_token: str,
    code: str,
    *,
    engine: Optional[Engine] = None,
) -> Dict[str, Any]:
    """
    Step 2 of Authentication:
    Verify 6-digit Authenticator code, activate 2FA (if in setup), and issue session token.
    """
    payload = verify_token(pre_auth_token)
    if not payload or payload.get("type") != "pre_auth":
        return {"success": False, "error": "Invalid or expired pre-auth session. Please sign in with Google again."}

    email = payload.get("sub", "").lower().strip()
    user_info = payload.get("user_info", {})
    auth_data = get_user_auth(email, engine=engine)
    if not auth_data:
        return {"success": False, "error": "User auth record not found."}

    now = time.time()
    if auth_data.get("lockout_until", 0) > now:
        remaining = int(auth_data["lockout_until"] - now)
        return {"success": False, "error": f"Account locked. Try again in {remaining} seconds."}

    secret = auth_data["totp_secret"]
    if not verify_totp(secret, code):
        locked = record_failed_attempt(email, engine=engine)
        if locked:
            return {"success": False, "error": "Too many failed attempts. Account locked for 10 minutes."}
        return {"success": False, "error": "Invalid 6-digit Authenticator code. Check your device time and try again."}

    # Verification successful
    if not auth_data.get("is_totp_enabled"):
        activate_totp(email, engine=engine)
    record_success_login(email, engine=engine)

    return _build_session_response(email, user_info)


def complete_backup_verification(
    pre_auth_token: str,
    backup_code: str,
    *,
    engine: Optional[Engine] = None,
) -> Dict[str, Any]:
    """Verify emergency backup code when phone / authenticator is inaccessible."""
    payload = verify_token(pre_auth_token)
    if not payload or payload.get("type") != "pre_auth":
        return {"success": False, "error": "Invalid or expired pre-auth session. Please sign in with Google again."}

    email = payload.get("sub", "").lower().strip()
    user_info = payload.get("user_info", {})

    if not consume_backup_code(email, backup_code, engine=engine):
        return {"success": False, "error": "Invalid backup recovery code."}

    return _build_session_response(email, user_info)
