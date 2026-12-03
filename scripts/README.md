# scripts

| Script | Purpose |
|---|---|
| `dev_postgres.py` | Local PostgreSQL 16 without admin rights (binaries from the `pgserver` wheel): `init`, `start`, `stop`, `status`, `url`. Data and generated passwords live in `.local/postgres` (git-ignored). On Windows the server is started detached from the console. |
| `dev_seed.py` | Development seed: `dev-admin`, `dev-tech` and the mock model configuration. Passwords are written to `.local/dev-credentials.json` (git-ignored), never printed. Refuses to run in production. Run from `backend/`. |
