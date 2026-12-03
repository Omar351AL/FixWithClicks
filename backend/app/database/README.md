# app/database

`base.py` (declarative base, naming conventions, portable `Uuid`/`JSONType`/`UTCDateTime`), `engine.py` (async engine and session factory; SQLite foreign keys enabled), `models.py` (imports every ORM model for Alembic and tests). Schema documentation: `docs/DATABASE_SCHEMA.md`.
