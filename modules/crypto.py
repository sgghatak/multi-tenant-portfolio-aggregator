from __future__ import annotations

import base64
import hashlib
import json
from typing import Any, Dict, Optional

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from modules.config import settings


def _resolve_master_key(master_key: Optional[str] = None) -> str:
    key = (master_key if master_key is not None else settings.AUTH_ENCRYPTION_KEY or "").strip()
    if not key:
        raise ValueError("AUTH_ENCRYPTION_KEY is required for secret encryption and decryption.")
    return key


def derive_tenant_fernet(
    tenant_id: str,
    master_key: Optional[str] = None,
    purpose: str = "portfolio-secret",
) -> Fernet:
    """Derive a tenant-isolated Fernet cipher using HKDF-SHA256."""
    clean_tid = (tenant_id or "").strip()
    if not clean_tid:
        raise ValueError("tenant_id is required to derive tenant encryption key.")

    resolved_key = _resolve_master_key(master_key)
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=clean_tid.encode("utf-8"),
        info=purpose.encode("utf-8"),
    )
    derived = hkdf.derive(resolved_key.encode("utf-8"))
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_secret(
    plaintext: str,
    tenant_id: str,
    master_key: Optional[str] = None,
    purpose: str = "portfolio-secret",
) -> str:
    """Encrypt a plaintext string under a tenant-scoped HKDF key."""
    if not plaintext:
        return ""
    fernet = derive_tenant_fernet(tenant_id=tenant_id, master_key=master_key, purpose=purpose)
    return fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(
    token: str,
    tenant_id: str,
    master_key: Optional[str] = None,
    purpose: str = "portfolio-secret",
) -> str:
    """Decrypt a ciphertext token under a tenant-scoped HKDF key; returns '' on invalid token."""
    if not token:
        return ""
    fernet = derive_tenant_fernet(tenant_id=tenant_id, master_key=master_key, purpose=purpose)
    try:
        return fernet.decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


def encrypt_json(
    payload: Dict[str, Any],
    tenant_id: str,
    master_key: Optional[str] = None,
    purpose: str = "portfolio-secret",
) -> str:
    """Serialize and encrypt a JSON dictionary under a tenant-scoped HKDF key."""
    if not payload:
        return ""
    serialized = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    return encrypt_secret(serialized, tenant_id=tenant_id, master_key=master_key, purpose=purpose)


def decrypt_json(
    token: str,
    tenant_id: str,
    master_key: Optional[str] = None,
    purpose: str = "portfolio-secret",
) -> Dict[str, Any]:
    """Decrypt and parse a JSON dictionary encrypted with encrypt_json."""
    raw = decrypt_secret(token, tenant_id=tenant_id, master_key=master_key, purpose=purpose)
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def decrypt_legacy_auth_secret(token: str, master_key: Optional[str] = None) -> str:
    """Decrypt legacy auth.db values encrypted with raw SHA-256(AUTH_ENCRYPTION_KEY)."""
    if not token:
        return ""
    resolved_key = _resolve_master_key(master_key)
    raw = hashlib.sha256(resolved_key.encode("utf-8")).digest()
    legacy_fernet = Fernet(base64.urlsafe_b64encode(raw))
    try:
        return legacy_fernet.decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


def hash_token(raw_token: str) -> str:
    """Return a deterministic SHA-256 hex digest for invite or session tokens."""
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()
