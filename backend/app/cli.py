"""Administrative command-line interface (``fwc-admin``).

Commands:

* ``create-admin``  - secure administrator bootstrap. Prompts for the password (never
  accepted as a command-line argument, so it does not end up in shell history). For
  unattended provisioning the password may be read from the environment variable named by
  ``--password-env``.
* ``generate-secrets`` - print new random values for FWC_JWT_SECRET and
  FWC_CREDENTIAL_ENCRYPTION_KEYS (to place in the server's environment file).
* ``check-config`` - validate settings and database connectivity.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import secrets
import sys

from sqlalchemy import text

from app.authorization.roles import Role
from app.configuration import get_settings
from app.core.credentials import CredentialCipher


async def _create_admin(username: str, display_name: str | None, password: str) -> int:
    from app.audit.service import record_audit
    from app.authentication.service import create_user
    from app.core.errors import AppError
    from app.database.engine import create_engine, create_session_factory

    settings = get_settings()
    engine = create_engine(settings)
    try:
        async with create_session_factory(engine)() as db:
            try:
                user = await create_user(db, username=username, display_name=display_name or username,
                                         password=password, role=Role.ADMINISTRATOR)
            except AppError as exc:
                problems = exc.details.get("problems") if exc.details else None
                print(f"error: {exc.message}" + (f" ({'; '.join(problems)})" if problems else ""),
                      file=sys.stderr)
                return 1
            record_audit(db, action="admin.bootstrap_administrator_created", actor_username="cli",
                         target_type="user", target_id=str(user.id), details={"username": user.username})
            await db.commit()
            print(f"Administrator '{user.username}' created.")
            return 0
    finally:
        await engine.dispose()


async def _check_config() -> int:
    from app.database.engine import create_engine

    settings = get_settings()
    print(f"environment: {settings.environment}")
    print(f"jwt secret: {'ok' if len(settings.jwt_secret.get_secret_value()) >= 32 else 'MISSING/WEAK'}")
    cipher = CredentialCipher(settings.credential_encryption_keys.get_secret_value())
    print(f"credential encryption: {'configured' if cipher.available else 'NOT CONFIGURED'}")
    engine = create_engine(settings)
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        print("database: ok")
        return 0
    except Exception as exc:
        print(f"database: FAILED ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fwc-admin", description="FixWithClicks administration")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-admin", help="Create an administrator account")
    create.add_argument("--username", required=True)
    create.add_argument("--display-name")
    create.add_argument("--password-env", help="Read the password from this environment variable")
    sub.add_parser("generate-secrets", help="Print new random secrets for the environment file")
    sub.add_parser("check-config", help="Validate configuration and database connectivity")
    args = parser.parse_args(argv)

    if args.command == "generate-secrets":
        print(f"FWC_JWT_SECRET={secrets.token_urlsafe(48)}")
        print(f"FWC_CREDENTIAL_ENCRYPTION_KEYS={CredentialCipher.generate_key()}")
        return 0
    if args.command == "check-config":
        return asyncio.run(_check_config())
    if args.password_env:
        password = os.environ.get(args.password_env, "")
        if not password:
            print(f"error: environment variable {args.password_env} is empty", file=sys.stderr)
            return 1
    else:
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Repeat password: "):
            print("error: passwords do not match", file=sys.stderr)
            return 1
    return asyncio.run(_create_admin(args.username, args.display_name, password))


if __name__ == "__main__":
    raise SystemExit(main())
