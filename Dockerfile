# The read-only web demo: recorded answers, no API key, no network at run time.
#   docker build -t techdocs .
#   docker run --rm -p 8000:8000 techdocs      # http://localhost:8000
# The header links back to the site listing the demos; --build-arg VITE_HOME_URL= removes it.

# 1. The web app (Vite + React).
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
ARG VITE_HOME_URL=https://planai.priv.pl/
RUN npm run build

# 2. Python, the samples, and the graph built at image build time.
FROM python:3.12-slim
# OpenMP and GLib for the OCR engines (OpenVINO, ONNX Runtime, headless OpenCV).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install ".[ocr]"

COPY config ./config
COPY recordings ./recordings
COPY samples ./samples
COPY eval ./eval
COPY --from=web /web/dist ./web/dist

# Ingest the samples (OCR included) and run the benchmark now, so the container starts
# serving at once. The OCR models are downloaded here, not at run time.
RUN python -m techdocs demo --prepare-only

RUN useradd --system --no-create-home techdocs && chown -R techdocs /app/data
USER techdocs

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["python", "-m", "techdocs", "demo", "--host", "0.0.0.0", "--port", "8000"]
