"""Auth schemas.

Emails use a pragmatic validator rather than pydantic EmailStr: TraceLens is
self-hosted and local accounts (e.g. admin@tracelens.local) must be able to
log in, while email-validator rejects reserved/special-use domains.
"""
from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$|^[A-Za-z0-9._%+-]+@localhost$")


def validate_email(value: str) -> str:
    v = value.strip().lower()
    if not EMAIL_RE.match(v) or ".." in v:
        raise ValueError("value is not a valid email address")
    return v


class RegisterIn(BaseModel):
    email: str
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(default="", max_length=200)
    org_name: str = Field(default="", max_length=200)

    _check_email = field_validator("email")(validate_email)


class LoginIn(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=128)

    _check_email = field_validator("email")(validate_email)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    role: str
    org_id: str | None = None
    is_active: bool
    last_login_at: datetime | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    demo_login_hint: str | None = None


class MessageOut(BaseModel):
    ok: bool = True
    detail: str = ""
