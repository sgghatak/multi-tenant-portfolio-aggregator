from typing import Optional, Dict, Any
from modules.auth.service import verify_token

try:
    from fastapi import Header, HTTPException, status
except ImportError:
    Header = None
    HTTPException = None
    status = None


def get_current_user(authorization: Optional[str] = None) -> Dict[str, Any]:
    """
    FastAPI dependency to authenticate requests using Bearer JWT.
    Extracts and validates session token, returning user details and RBAC permissions.
    """
    if not authorization:
        if HTTPException and status:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing Authorization header",
                headers={"WWW-Authenticate": "Bearer"},
            )
        raise ValueError("Missing Authorization header")

    parts = authorization.strip().split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        if HTTPException and status:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Authorization header format. Expected 'Bearer <token>'",
                headers={"WWW-Authenticate": "Bearer"},
            )
        raise ValueError("Invalid Authorization header format")

    token = parts[1]
    payload = verify_token(token)
    if not payload or payload.get("type") != "session":
        if HTTPException and status:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired or invalid. Please sign in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        raise ValueError("Session expired or invalid")

    from modules.config import settings

    return {
        "user_id": payload.get("user_id", ""),
        "tenant_id": payload.get("tenant_id") or settings.DEFAULT_TENANT_ID,
        "email": payload.get("sub"),
        "name": payload.get("name", "User"),
        "picture": payload.get("picture", ""),
        "role": payload.get("role", "member"),
        "is_platform_admin": bool(payload.get("is_platform_admin", False)),
        "allowed_member_ids": payload.get("allowed_member_ids", payload.get("allowed_owners", ["*"])),
        "allowed_owners": payload.get("allowed_owners", ["*"]),
    }
