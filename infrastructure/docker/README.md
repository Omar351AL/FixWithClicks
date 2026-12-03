# infrastructure/docker

`backend.Dockerfile` builds the API image from the repository root (`docker build -f infrastructure/docker/backend.Dockerfile .`). It installs `fwc_instruments`, `fwc_simulator` and the backend, runs as UID 10001, checks `/api/v1/health/ready`, applies migrations on start and runs one Uvicorn worker (in-process runner and event bus). `.dockerignore` at the root keeps secrets, virtual environments, the desktop app and docs out of the build context.
