"""Compatibility module: the audit model lives in ``models/platform.py``.

``core/audit.py`` imports ``models.audit.AuditLog``; this shim keeps that
import path working without touching foundation files.
"""
from .platform import AuditLog

__all__ = ["AuditLog"]
