FROM python:3.12-slim

WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY seasons ./seasons

# Render (or any host) sets $PORT. Answer keys come from the SEASON_SECRETS variable, never from the image.
# With SQLite (the default) run a single replica; set DATABASE_URL to Postgres to run several.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
