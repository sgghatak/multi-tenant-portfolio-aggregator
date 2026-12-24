import time
import hmac
import hashlib
import struct
import base64
import secrets
import urllib.parse
from typing import List, Tuple


def generate_totp_secret(length_bytes: int = 20) -> str:
    """Generate a random base32 encoded secret for RFC 6238 TOTP."""
    raw = secrets.token_bytes(length_bytes)
    return base64.b32encode(raw).decode("utf-8").replace("=", "")


def get_totp_uri(secret: str, email: str, issuer: str = "PortfolioAggregator") -> str:
    """
    Format standard otpauth URI compatible with Google Authenticator,
    Microsoft Authenticator, and Authy.
    """
    label = f"{issuer}:{email}"
    params = {
        "secret": secret,
        "issuer": issuer,
        "algorithm": "SHA1",
        "digits": "6",
        "period": "30",
    }
    query = urllib.parse.urlencode(params)
    return f"otpauth://totp/{urllib.parse.quote(label)}?{query}"


def get_hotp_code(secret_b32: str, counter: int) -> str:
    """Compute HOTP code according to RFC 4226."""
    # Normalize base32 secret padding
    padding = "=" * ((8 - len(secret_b32) % 8) % 8)
    key = base64.b32decode(secret_b32.upper() + padding)
    msg = struct.pack(">Q", counter)
    h = hmac.new(key, msg, hashlib.sha1).digest()
    o = h[19] & 0x0F
    code = (struct.unpack(">I", h[o : o + 4])[0] & 0x7FFFFFFF) % 1000000
    return f"{code:06d}"


def get_current_totp(secret_b32: str, time_step: int = 30) -> str:
    """Compute the current 6-digit TOTP code for the given secret."""
    counter = int(time.time() // time_step)
    return get_hotp_code(secret_b32, counter)


def verify_totp(secret_b32: str, user_code: str, time_step: int = 30, valid_window: int = 1) -> bool:
    """
    Verify user-supplied 6-digit code with window tolerance (default +- 1 step = 30s drift).
    """
    if not secret_b32 or not user_code:
        return False

    user_code_str = str(user_code).strip().replace(" ", "")
    if len(user_code_str) != 6 or not user_code_str.isdigit():
        return False

    current_counter = int(time.time() // time_step)
    for offset in range(-valid_window, valid_window + 1):
        test_counter = current_counter + offset
        if hmac.compare_digest(get_hotp_code(secret_b32, test_counter), user_code_str):
            return True
    return False


def generate_backup_codes(count: int = 8) -> Tuple[List[str], List[str]]:
    """
    Generate single-use backup recovery codes.
    Returns:
        plain_codes: List of 8 codes formatted as "XXXX-XXXX" for user to download/copy
        hashed_codes: List of SHA-256 hex strings for safe database storage
    """
    plain = []
    hashed = []
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # visually unambiguous chars
    for _ in range(count):
        part1 = "".join(secrets.choice(alphabet) for _ in range(4))
        part2 = "".join(secrets.choice(alphabet) for _ in range(4))
        code = f"{part1}-{part2}"
        plain.append(code)
        hashed.append(hashlib.sha256(code.encode("utf-8")).hexdigest())
    return plain, hashed


def verify_backup_code(plain_code: str, hashed_codes: List[str]) -> Tuple[bool, List[str]]:
    """
    Verify a backup code against hashed list.
    If valid, consumes the code and returns (True, updated_hashed_codes).
    """
    clean_code = plain_code.strip().upper()
    code_hash = hashlib.sha256(clean_code.encode("utf-8")).hexdigest()
    if code_hash in hashed_codes:
        new_list = [h for h in hashed_codes if h != code_hash]
        return True, new_list
    return False, hashed_codes
