FROM python:3.12-slim

WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# Run as an unprivileged user. It owns /srv only so the SQLite fallback can write /srv/frostvale.db.
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin app && chown app:app /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY seasons ./seasons

USER app

# Render (or any host) sets $PORT. Answer keys come from the SEASON_SECRETS variable, never from the image.
# With SQLite (the default) run a single replica; set DATABASE_URL to Postgres to run several.
# Proxy headers are off: the app reads X-Forwarded-For itself, trusting TRUSTED_PROXY_HOPS entries from the right.
# exec replaces the shell, so uvicorn is PID 1 and gets SIGTERM to shut down cleanly.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-proxy-headers"]
