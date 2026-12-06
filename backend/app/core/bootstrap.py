"""Bootstrap administrator creation shared by server startup and seed script."""
from __future__ import annotations

import logging
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import User
from .config import settings
from .security import hash_password

logger = logging.getLogger("tracelens.bootstrap")


def ensure_bootstrap_admin(db: Session) -> bool:
    """Create the bootstrap administrator when configured and missing.

    Returns True when a new administrator was created. Existing users are
    never modified - the demo seed and reboots cannot overwrite credentials.
    """
    if not settings.bootstrap_admin_email:
        return False
    existing = db.scalar(select(User.id).where(User.email == settings.bootstrap_admin_email))
    if existing is not None:
        return False
    password = settings.bootstrap_admin_password or secrets.token_urlsafe(12)
    admin = User(
        email=settings.bootstrap_admin_email,
        password_hash=hash_password(password),
        full_name="Administrator",
        role="administrator",
    )
    db.add(admin)
    db.commit()
    if not settings.bootstrap_admin_password:
        logger.warning(
            "BOOTSTRAP ADMIN created for %s with generated password: %s (shown once; store it securely)",
            settings.bootstrap_admin_email, password,
        )
    else:
        logger.info("bootstrap admin created for %s", settings.bootstrap_admin_email)
    return True
