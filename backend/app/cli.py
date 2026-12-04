"""Administrative command-line interface (``fwc-admin``), run on the server.

Accounts
* ``create-admin`` / ``create-user`` - create accounts. Passwords are prompted for (never
  accepted as arguments, so they do not reach shell history) or, for automation, read
  from the environment variable named by ``--password-env``.

AI providers (credentials are read with a hidden prompt, encrypted, never printed)
* ``set-provider-key`` - store or replace the API key of a model configuration; creates
  the configuration (disabled until a model is chosen) if it does not exist.
* ``list-models`` - discover the models available to a configuration's key.
* ``use-model`` - choose the model, enable the configuration, test it, optionally make it
  the default.
* ``test-model`` - connection test (``--generate`` also sends a one-line prompt).

Operations
* ``generate-secrets`` - new values for FWC_JWT_SECRET and FWC_CREDENTIAL_ENCRYPTION_KEYS.
* ``check-config`` - validate settings and database connectivity.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import secrets
import sys
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.authorization.roles import Role
from app.configuration import get_settings
from app.core.credentials import CredentialCipher

UNSELECTED_MODEL = "not-selected"


async def _with_db(action: Callable[[AsyncSession], Awaitable[int]]) -> int:
    from app.database.engine import create_engine, create_session_factory

    engine = create_engine(get_settings())
    try:
        async with create_session_factory(engine)() as db:
            return await action(db)
    finally:
        await engine.dispose()


def _read_secret(prompt: str, env_name: str | None) -> str:
    if env_name:
        value = os.environ.get(env_name, "")
        if not value:
            raise SystemExit(f"error: environment variable {env_name} is empty")
        return value.strip()
    value = getpass.getpass(prompt).strip()
    if not value:
        raise SystemExit("error: nothing entered")
    return value


# ---------------------------------------------------------------------- accounts
async def _create_user(username: str, display_name: str | None, password: str, role: Role) -> int:
    from app.audit.service import record_audit
    from app.authentication.service import create_user
    from app.core.errors import AppError

    async def action(db: AsyncSession) -> int:
        try:
            user = await create_user(
                db, username=username, display_name=display_name or username, password=password, role=role
            )
        except AppError as exc:
            problems = exc.details.get("problems") if exc.details else None
            print(
                f"error: {exc.message}" + (f" ({'; '.join(problems)})" if problems else ""), file=sys.stderr
            )
            return 1
        record_audit(
            db,
            action="admin.cli_user_created",
            actor_username="cli",
            target_type="user",
            target_id=str(user.id),
            details={"username": user.username, "role": user.role},
        )
        await db.commit()
        print(f"{role.value.capitalize()} '{user.username}' created.")
        return 0

    return await _with_db(action)


def _password(args: argparse.Namespace) -> str:
    if args.password_env:
        return _read_secret("", args.password_env)
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        raise SystemExit("error: passwords do not match")
    return password


# ---------------------------------------------------------------------- providers
async def _find_config(db: AsyncSession, name: str) -> Any:
    from app.ai.model_management.models import ModelConfiguration

    return await db.scalar(select(ModelConfiguration).where(ModelConfiguration.display_name == name))


def _provider_for(cfg: Any) -> Any:
    from app.ai.model_management.service import build_provider

    settings = get_settings()
    cipher = CredentialCipher(settings.credential_encryption_keys.get_secret_value())
    return build_provider(cfg, cipher, allow_private_endpoints=settings.allow_private_provider_endpoints)


async def _set_provider_key(args: argparse.Namespace) -> int:
    from app.ai.model_management import service
    from app.ai.providers.registry import PROVIDERS
    from app.audit.service import record_audit
    from app.core.errors import AppError

    if args.provider not in PROVIDERS or not PROVIDERS[args.provider].requires_api_key:
        print(
            "error: provider must be one of: "
            + ", ".join(k for k, d in PROVIDERS.items() if d.requires_api_key),
            file=sys.stderr,
        )
        return 1
    api_key = _read_secret(f"API key for '{args.name}' (input hidden): ", args.api_key_env)
    settings = get_settings()
    cipher = CredentialCipher(settings.credential_encryption_keys.get_secret_value())

    async def action(db: AsyncSession) -> int:
        cfg = await _find_config(db, args.name)
        try:
            if cfg is None:
                body = service.ModelConfigurationCreate(
                    provider=args.provider,
                    display_name=args.name,
                    model_identifier=UNSELECTED_MODEL,
                    enabled=False,
                    api_key=api_key,
                    base_url=args.base_url,
                    max_output_tokens=args.max_output_tokens,
                    max_retries=4,
                )
                cfg = await service.create_configuration(
                    db, body, user=None, settings=settings, cipher=cipher
                )
                change = "created"
            else:
                if cfg.provider != args.provider:
                    print(f"error: '{args.name}' uses provider {cfg.provider}", file=sys.stderr)
                    return 1
                fields: dict[str, Any] = {"api_key": api_key}
                if args.base_url:
                    fields["base_url"] = args.base_url
                await service.update_configuration(
                    db,
                    cfg,
                    service.ModelConfigurationUpdate(**fields),
                    user=None,
                    cipher=cipher,
                    settings=settings,
                )
                change = "credential replaced"
        except AppError as exc:
            print(f"error: {exc.message}", file=sys.stderr)
            return 1
        record_audit(
            db,
            action="ai.cli_provider_key_set",
            actor_username="cli",
            target_type="model_configuration",
            target_id=str(cfg.id),
            details={"provider": cfg.provider, "change": change},
        )
        await db.commit()
        print(
            f"Configuration '{cfg.display_name}' ({cfg.provider}): {change}; key stored encrypted "
            f'({cfg.api_key_hint}). Next: fwc-admin list-models --name "{cfg.display_name}"'
        )
        return 0

    return await _with_db(action)


async def _list_models(args: argparse.Namespace) -> int:
    from app.ai.providers.base import ProviderError

    async def action(db: AsyncSession) -> int:
        cfg = await _find_config(db, args.name)
        if cfg is None:
            print(f"error: no configuration named '{args.name}'", file=sys.stderr)
            return 1
        provider = _provider_for(cfg)
        try:
            models = await provider.list_models()
        except ProviderError as err:
            print(f"error: {err.message}", file=sys.stderr)
            return 1
        finally:
            await provider.aclose()
        for m in sorted((m for m in models if m.supports_generation), key=lambda m: m.identifier):
            limits = f"in {m.input_token_limit or '?'} / out {m.output_token_limit or '?'}"
            print(f"{m.identifier:<45} {limits:<26} {m.display_name or ''}")
        print(f"{sum(1 for m in models if m.supports_generation)} generation models")
        return 0

    return await _with_db(action)


async def _test(cfg: Any, generate: bool) -> tuple[bool, str]:
    provider = _provider_for(cfg)
    try:
        result = await provider.test_connection(cfg.model_identifier, generate=generate)
    finally:
        await provider.aclose()
    return result.ok, result.message


async def _use_model(args: argparse.Namespace) -> int:
    from app.ai.model_management import service
    from app.audit.service import record_audit
    from app.core.errors import AppError
    from app.core.time import utcnow

    settings = get_settings()
    cipher = CredentialCipher(settings.credential_encryption_keys.get_secret_value())

    async def action(db: AsyncSession) -> int:
        cfg = await _find_config(db, args.name)
        if cfg is None:
            print(f"error: no configuration named '{args.name}'", file=sys.stderr)
            return 1
        fields: dict[str, Any] = {"model_identifier": args.model}
        if args.max_output_tokens:
            fields["max_output_tokens"] = args.max_output_tokens
        try:
            await service.update_configuration(
                db,
                cfg,
                service.ModelConfigurationUpdate(**fields),
                user=None,
                cipher=cipher,
                settings=settings,
            )
        except AppError as exc:
            print(f"error: {exc.message}", file=sys.stderr)
            return 1
        ok, message = await _test(cfg, generate=False)
        cfg.last_test_at, cfg.last_test_outcome, cfg.last_test_message = (
            utcnow(),
            "success" if ok else "failure",
            message,
        )
        print(f"Connection test: {'OK' if ok else 'FAILED'} - {message}")
        if not ok:
            await db.commit()
            return 1
        try:
            await service.update_configuration(
                db,
                cfg,
                service.ModelConfigurationUpdate(enabled=True),
                user=None,
                cipher=cipher,
                settings=settings,
            )
            if args.default:
                await service.set_default(db, cfg, None)
        except AppError as exc:
            print(f"error: {exc.message}", file=sys.stderr)
            return 1
        record_audit(
            db,
            action="ai.cli_model_selected",
            actor_username="cli",
            target_type="model_configuration",
            target_id=str(cfg.id),
            details={"model": args.model, "default": bool(args.default)},
        )
        await db.commit()
        print(
            f"'{cfg.display_name}' now uses {cfg.model_identifier}; enabled"
            + ("; default diagnostic model." if args.default else ".")
        )
        return 0

    return await _with_db(action)


async def _test_model(args: argparse.Namespace) -> int:
    async def action(db: AsyncSession) -> int:
        cfg = await _find_config(db, args.name)
        if cfg is None:
            print(f"error: no configuration named '{args.name}'", file=sys.stderr)
            return 1
        ok, message = await _test(cfg, generate=args.generate)
        print(f"{'OK' if ok else 'FAILED'} - {message}")
        return 0 if ok else 1

    return await _with_db(action)


# ---------------------------------------------------------------------- operations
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

    for name, help_text in (
        ("create-admin", "Create an administrator account"),
        ("create-user", "Create an account with a chosen role"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--username", required=True)
        p.add_argument("--display-name")
        p.add_argument("--password-env", help="Read the password from this environment variable")
        if name == "create-user":
            p.add_argument("--role", choices=[r.value for r in Role], required=True)

    p = sub.add_parser("set-provider-key", help="Store an AI provider API key (hidden prompt)")
    p.add_argument("--name", required=True, help="Configuration display name, e.g. Gemini")
    p.add_argument("--provider", required=True)
    p.add_argument("--base-url", help="Endpoint for OpenAI-compatible providers")
    p.add_argument("--max-output-tokens", type=int, default=8192)
    p.add_argument("--api-key-env", help="Read the key from this environment variable instead")

    p = sub.add_parser("list-models", help="List models available to a configuration's key")
    p.add_argument("--name", required=True)

    p = sub.add_parser("use-model", help="Select, test, enable (and optionally default) a model")
    p.add_argument("--name", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--max-output-tokens", type=int)
    p.add_argument("--default", action="store_true")

    p = sub.add_parser("test-model", help="Test a configuration")
    p.add_argument("--name", required=True)
    p.add_argument("--generate", action="store_true", help="Also send a one-line prompt (uses tokens)")

    sub.add_parser("generate-secrets", help="Print new random secrets for the environment file")
    sub.add_parser("check-config", help="Validate configuration and database connectivity")
    args = parser.parse_args(argv)

    if args.command == "generate-secrets":
        print(f"FWC_JWT_SECRET={secrets.token_urlsafe(48)}")
        print(f"FWC_CREDENTIAL_ENCRYPTION_KEYS={CredentialCipher.generate_key()}")
        return 0
    if args.command == "check-config":
        return asyncio.run(_check_config())
    if args.command in ("create-admin", "create-user"):
        role = Role.ADMINISTRATOR if args.command == "create-admin" else Role(args.role)
        return asyncio.run(_create_user(args.username, args.display_name, _password(args), role))
    handlers = {
        "set-provider-key": _set_provider_key,
        "list-models": _list_models,
        "use-model": _use_model,
        "test-model": _test_model,
    }
    return asyncio.run(handlers[args.command](args))


if __name__ == "__main__":
    raise SystemExit(main())
