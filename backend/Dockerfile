# Default backend image — multi-arch (linux/amd64 + linux/arm64), CPU-only.
# Works on M-series Macs and on Ubuntu hosts without a GPU.
# For NVIDIA GPU hosts, use Dockerfile.gpu via docker-compose.gpu.yml.

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md ./
COPY app ./app
RUN pip install --upgrade pip && pip install -e .

# Volumes mounted from the host hold job data and cached model weights.
ENV JOBS_DIR=/data/jobs \
    MODEL_CACHE_DIR=/data/models \
    HF_HOME=/data/models \
    XDG_CACHE_HOME=/data/models

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
