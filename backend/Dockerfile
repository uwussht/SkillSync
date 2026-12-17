# SkillSync API.
# LibreOffice is needed for DOCX -> PDF, and DejaVu/Noto for Kazakh letters.
FROM python:3.13-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/home/app

RUN apt-get update && apt-get install -y --no-install-recommends \
        libreoffice-writer \
        libreoffice-core \
        fonts-dejavu \
        fonts-noto-core \
        curl \
    && rm -rf /var/lib/apt/lists/* \
    && fc-cache -f

WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY app ./app

# LibreOffice and the SQLite file need a writable home and data directory.
RUN useradd --create-home --home-dir /home/app --uid 10001 app \
    && mkdir -p /data/storage \
    && chown -R app:app /app /data /home/app
USER app

ENV DATABASE_URL=sqlite:////data/skillsync.db \
    STORAGE_DIR=/data/storage \
    SOFFICE_BIN=soffice \
    DOCX_FONT="DejaVu Sans" \
    DEMO_MODE=true \
    CORS_ORIGINS=""

VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT:-8000}/api/health" || exit 1

# A host such as Render assigns the port through $PORT; 8000 is the local default.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
