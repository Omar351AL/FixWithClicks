"""Import every ORM model so ``Base.metadata`` is complete (used by Alembic and tests)."""

from app.administration.models import AppSetting
from app.ai.model_management.models import (
    ModelConfiguration,
    ModelConfigurationRevision,
    ProviderCallLog,
)
from app.audit.models import AuditEvent
from app.authentication.models import RefreshToken, User
from app.database.base import Base
from app.diagnostics.models import (
    Diagnosis,
    Hypothesis,
    Observation,
    RepairRecommendation,
    TechnicianRequest,
)
from app.measurements.models import Measurement
from app.reports.models import DiagnosticReport
from app.sessions.models import DiagnosticSession, SessionEvent, SessionMessage, ToolInvocation

__all__ = [
    "AppSetting",
    "AuditEvent",
    "Base",
    "Diagnosis",
    "DiagnosticReport",
    "DiagnosticSession",
    "Hypothesis",
    "Measurement",
    "ModelConfiguration",
    "ModelConfigurationRevision",
    "Observation",
    "ProviderCallLog",
    "RefreshToken",
    "RepairRecommendation",
    "SessionEvent",
    "SessionMessage",
    "TechnicianRequest",
    "ToolInvocation",
    "User",
]
