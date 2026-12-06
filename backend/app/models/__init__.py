"""SQLAlchemy models. Importing this package registers every table."""
from .user import (
    ROLE_ADMIN,
    ROLE_ANALYST,
    ROLE_AUDITOR,
    ROLE_VIEWER,
    ROLES,
    Organization,
    User,
    Workspace,
    WorkspaceMembership,
)
from .assessment import (
    ASSESSMENT_TYPES,
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_DRAFT,
    STATUS_FAILED,
    STATUS_QUEUED,
    STATUS_RUNNING,
    Assessment,
    AssessmentScope,
    AuthorizationRecord,
    ScanJob,
    ScanResult,
)
from .asset import ASSET_TYPES, REL_CONFIRMED, REL_INFERRED, Asset, AssetRelationship
from .finding import (
    CATEGORIES,
    FINDING_STATUSES,
    PRIORITIES,
    SEVERITIES,
    Evidence,
    Finding,
    RemediationTask,
    RiskScore,
)
from .platform import (
    AuditLog,
    Integration,
    MonitoringSchedule,
    Notification,
    Report,
    Setting,
)

__all__ = [
    "Organization", "User", "Workspace", "WorkspaceMembership", "ROLES",
    "Assessment", "AssessmentScope", "AuthorizationRecord", "ScanJob", "ScanResult",
    "Asset", "AssetRelationship",
    "Evidence", "Finding", "RemediationTask", "RiskScore",
    "AuditLog", "Integration", "MonitoringSchedule", "Notification", "Report", "Setting",
]
