# FixWithClicks backend API image.
# Build context: repository root.
#   docker build -f infrastructure/docker/backend.Dockerfile -t fixwithclicks-api .

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin fwc

WORKDIR /srv/fixwithclicks
COPY integrations/instruments ./integrations/instruments
COPY simulator ./simulator
COPY backend ./backend

RUN pip install ./integrations/instruments ./simulator ./backend \
    && rm -rf /root/.cache

USER fwc
WORKDIR /srv/fixwithclicks/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/ready', timeout=4).status == 200 else 1)"

# Migrations run on start-up (idempotent). One worker: the session runner and the
# WebSocket event bus are in-process (see docs/ARCHITECTURE.md, scaling limitations).
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.asgi:app --host 0.0.0.0 --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips=\"${FWC_FORWARDED_ALLOW_IPS:-127.0.0.1}\""]
