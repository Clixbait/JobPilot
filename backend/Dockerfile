# JobPilot backend (FastAPI). Built and run by Railway.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Don't run as root.
RUN useradd --create-home jobpilot && chown -R jobpilot /app
USER jobpilot

EXPOSE 8000
# One process on purpose: the background scheduler must only run once.
# --proxy-headers: trust Railway's proxy for the real scheme/client IP.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*' --no-server-header"]
