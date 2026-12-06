"""Password hashing, JWT issuing/verification and secret encryption helpers."""
from __future__ import annotations

import base64
import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

from .config import settings

# --- passwords (bcrypt) -----------------------------------------------------


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


# --- JWT --------------------------------------------------------------------


def create_access_token(user_id: str, role: str, org_id: str, extra: dict[str, Any] | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "role": role,
        "org": org_id,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "jti": uuid.uuid4().hex,
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        return None


# --- symmetric encryption for stored integration API keys -------------------

_fernet: Fernet | None = None


def _fernet_instance() -> Fernet:
    global _fernet
    if _fernet is None:
        key = base64.urlsafe_b64encode(hashlib.sha256(settings.secret_key.encode("utf-8")).digest())
        _fernet = Fernet(key)
    return _fernet


def encrypt_secret(value: str) -> str:
    if not value:
        return ""
    return _fernet_instance().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(value: str) -> str:
    if not value:
        return ""
    try:
        return _fernet_instance().decrypt(value.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError):
        return ""


# --- redaction helpers ------------------------------------------------------


def mask_email(email: str) -> str:
    """Mask an email for logs/UI, e.g. ``john.doe@acme.com`` -> ``j***@a***.com``."""
    local, _, domain = email.partition("@")
    if not domain:
        return "***"
    masked_local = local[:1] + "***" if local else "***"
    dot = domain.rfind(".")
    if dot > 1:
        masked_domain = domain[:1] + "***" + domain[dot:]
    else:
        masked_domain = domain[:1] + "***"
    return f"{masked_local}@{masked_domain}"


def mask_secret(value: str, keep: int = 4) -> str:
    """Never display a complete secret value."""
    if not value:
        return ""
    if len(value) <= keep + 2:
        return "*" * len(value)
    return value[:keep] + "*" * min(12, len(value) - keep - 2) + value[-2:]


def redact_mapping(meta: dict | None) -> dict:
    """Redact sensitive keys before writing anything to logs or audit records."""
    sensitive = ("password", "token", "secret", "api_key", "apikey", "authorization", "cookie")
    cleaned: dict = {}
    for k, v in (meta or {}).items():
        if any(s in str(k).lower() for s in sensitive):
            cleaned[str(k)] = "[REDACTED]"
        else:
            cleaned[str(k)] = v
    return cleaned
