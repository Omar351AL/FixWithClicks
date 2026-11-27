"""Diagnostic session policy (budgets and fallback) managed by administrators."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.administration.models import AppSetting

POLICY_KEY = "diagnostic_policy"


class DiagnosticPolicy(BaseModel):
    max_model_turns_per_session: int = Field(default=40, ge=1, le=500)
    max_tool_calls_per_session: int = Field(default=150, ge=1, le=2000)
    #: 0 disables the token budget (the mock provider reports zero tokens).
    max_tokens_per_session: int = Field(default=400_000, ge=0, le=50_000_000)
    max_consecutive_text_turns: int = Field(default=2, ge=1, le=10)
    #: Fallback is disabled by default; it never activates paid providers implicitly.
    allow_provider_fallback: bool = False
    fallback_model_configuration_id: uuid.UUID | None = None


async def get_policy(db: AsyncSession) -> DiagnosticPolicy:
    row = await db.get(AppSetting, POLICY_KEY)
    if row is None:
        return DiagnosticPolicy()
    return DiagnosticPolicy.model_validate(row.value)


async def save_policy(db: AsyncSession, policy: DiagnosticPolicy, user_id: uuid.UUID) -> None:
    row = await db.get(AppSetting, POLICY_KEY)
    value = policy.model_dump(mode="json")
    if row is None:
        db.add(AppSetting(key=POLICY_KEY, value=value, updated_by=user_id))
    else:
        row.value = value
        row.updated_by = user_id
