"""Append-only audit logging service.

Audit records are written for security-relevant events. Sensitive keys are
redacted before persisting and audit rows are never updated or deleted by the
application.
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.orm import Session

from ..models.audit import AuditLog
from .security import redact_mapping

logger = logging.getLogger("tracelens.audit")

# Actions audited across the platform
ACTION_LOGIN = "auth.login"
ACTION_LOGIN_FAILED = "auth.login_failed"
ACTION_REGISTER = "auth.register"
ACTION_ASSESSMENT_CREATE = "assessment.create"
ACTION_SCOPE_MODIFY = "assessment.scope_modify"
ACTION_SCAN_EXECUTE = "scan.execute"
ACTION_INTEGRATION_CALL = "integration.call"
ACTION_FINDING_CHANGE = "finding.change"
ACTION_REPORT_GENERATE = "report.generate"
ACTION_REMEDIATION_VERIFY = "remediation.verify"
ACTION_USER_MANAGEMENT = "user.management"


def record_audit(
    db: Session,
    *,
    user_id: str | None = None,
    username: str | None = None,
    action: str,
    assessment_id: str | None = None,
    target: str | None = None,
    result: str = "success",
    meta: dict[str, Any] | None = None,
    ip: str | None = None,
) -> None:
    """Append an audit record. Never raises - auditing must not break requests."""
    try:
        entry = AuditLog(
            user_id=user_id,
            username=username,
            action=action,
            assessment_id=assessment_id,
            target=target,
            result=result,
            meta=redact_mapping(meta),
            ip_address=ip,
        )
        db.add(entry)
        db.commit()
    except Exception:  # pragma: no cover - auditing must never break a request
        db.rollback()
        logger.exception("failed to write audit record for action=%s", action)
