FROM python:3.11-slim-bookworm

# Hugging Face Spaces Docker requires the app to listen on 0.0.0.0:7860.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HUB_DISABLE_SYMLINKS_WARNING=1 \
    ENV=production \
    HOST=0.0.0.0 \
    PORT=7860 \
    STORAGE_DIR=/app/data/storage \
    UPLOAD_DIR=/app/data/storage/uploads \
    PROCESSED_DIR=/app/data/storage/processed \
    DATABASE_URL=sqlite:////app/data/storage/clipforge.db \
    HF_HOME=/app/data/hf-cache \
    TMPDIR=/tmp/clipforge \
    WHISPER_MODEL=base \
    WHISPER_DEVICE=cpu \
    WHISPER_COMPUTE_TYPE=int8 \
    MAX_UPLOAD_MB=200 \
    YOUTUBE_MAX_FILE_MB=200 \
    MAX_CONCURRENT_JOBS=1 \
    RETENTION_MIN_FREE_GB=1 \
    CORS_ORIGINS=https://clipforge-ai.vercel.app

WORKDIR /app

# FFmpeg/FFprobe are used for validation, blur/overlay rendering and subtitles.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r /app/requirements.txt

COPY . /app

# Spaces may run a non-root user. Create every writable path up front and hand
# it to UID 1000 so SQLite, uploads, rendered clips and the Whisper cache work.
RUN if ! id -u 1000 >/dev/null 2>&1; then \
      useradd --create-home --uid 1000 --shell /bin/bash appuser; \
    fi \
    && mkdir -p /app/data/storage/uploads \
               /app/data/storage/processed \
               /app/data/hf-cache \
               /tmp/clipforge \
    && chown -R 1000:1000 /app /tmp/clipforge

USER 1000

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/api/health', timeout=3)"

# HF Spaces uses 7860; Render sets PORT=10000. Support both.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860} --log-level info"]
