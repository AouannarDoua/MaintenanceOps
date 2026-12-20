# syntax=docker/dockerfile:1

# MaintenanceOps API image.
# The model bundle is baked into the image: generate it first with
# `python -m ml.package`, or download the accepted bundle in CI before building.
FROM python:3.12-slim

ARG APP_GIT_SHA=""
ARG APP_VERSION="0.1.0"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENV=production \
    APP_GIT_SHA=${APP_GIT_SHA} \
    APP_VERSION=${APP_VERSION} \
    MODEL_DIR=/app/bundle \
    DATABASE_URL=sqlite:////app/var/maintenanceops.db \
    CORS_ALLOWED_ORIGINS="" \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1

WORKDIR /app

# Install serving dependencies first so this layer stays cached when only
# application code or the model bundle changes.
COPY requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

# ml/ is required at inference time because the joblib artifact references
# ml.preprocess.PhysicsFeatures. bundle/ contains the verified model files.
COPY app ./app
COPY ml ./ml
COPY bundle ./bundle

# Run as a non-root user. /app/var is the only writable application directory
# and is backed by a volume in Docker Compose / a PVC in Kubernetes.
RUN addgroup --system --gid 10001 app \
    && adduser --system --uid 10001 --ingroup app --home /app appuser \
    && mkdir -p /app/var \
    && chown -R appuser:app /app/var

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
