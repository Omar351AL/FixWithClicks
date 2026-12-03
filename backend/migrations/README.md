# migrations

Alembic environment (`env.py`, async, URL from application settings) and revisions in `versions/`. Initial revision `ccbe0f5ee89a` creates the full schema.

Workflow: change models, `alembic revision --autogenerate -m "description"`, review the generated file, `alembic upgrade head`, then `alembic check` (must report no differences). CI applies, checks and downgrades the migrations on PostgreSQL.
