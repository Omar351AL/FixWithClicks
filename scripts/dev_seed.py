"""Seed a local development database with test accounts and the mock model.

Creates (if missing):

* administrator ``dev-admin`` and technician ``dev-tech`` with random passwords;
* an enabled "Deterministic mock (testing)" model configuration.

Generated passwords are written to ``.local/dev-credentials.json`` (git-ignored) and are
never printed. Development use only: refuses to run when FWC_ENVIRONMENT=production.

Run from the backend directory so ``backend/.env`` is loaded::

    cd backend
    .venv/Scripts/python ../scripts/dev_seed.py
"""

from __future__ import annotations

import asyncio
import json
import secrets
import sys
from pathlib import Path

from sqlalchemy import select

from app.ai.model_management.models import ModelConfiguration
from app.ai.providers.mock import MOCK_MODEL_ID
from app.authentication.models import User
from app.authentication.service import create_user
from app.authorization.roles import Role
from app.configuration import get_settings
from app.database.engine import create_engine, create_session_factory

CREDENTIALS = Path(__file__).resolve().parents[1] / ".local" / "dev-credentials.json"


async def main() -> int:
    settings = get_settings()
    if settings.is_production:
        print("Refusing to seed a production environment.", file=sys.stderr)
        return 1
    stored = json.loads(CREDENTIALS.read_text()) if CREDENTIALS.exists() else {}
    engine = create_engine(settings)
    try:
        async with create_session_factory(engine)() as db:
            for username, role in (("dev-admin", Role.ADMINISTRATOR), ("dev-tech", Role.TECHNICIAN)):
                if await db.scalar(select(User.id).where(User.username == username)):
                    continue
                password = stored.get(username) or f"Dev-{secrets.token_urlsafe(12)}"
                await create_user(db, username=username, display_name=username.replace("-", " ").title(),
                                  password=password, role=role)
                stored[username] = password
                print(f"created user {username} ({role.value})")
            mock_exists = await db.scalar(
                select(ModelConfiguration.id).where(ModelConfiguration.provider == "mock")
            )
            if not mock_exists:
                has_default = await db.scalar(
                    select(ModelConfiguration.id).where(ModelConfiguration.is_default.is_(True))
                )
                db.add(ModelConfiguration(
                    provider="mock", display_name="Deterministic mock (testing)",
                    model_identifier=MOCK_MODEL_ID, capabilities=["text_generation", "tool_calling"],
                    is_default=has_default is None,
                ))
                print("created mock model configuration")
            await db.commit()
    finally:
        await engine.dispose()
    CREDENTIALS.parent.mkdir(parents=True, exist_ok=True)
    CREDENTIALS.write_text(json.dumps(stored, indent=2))
    print(f"credentials stored in {CREDENTIALS} (git-ignored)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
