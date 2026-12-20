# Multi-stage CPU or optional CUDA production image for Mandala Studio
FROM node:22-slim AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci || npm install
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim AS runtime
WORKDIR /app/backend

# System libraries for CairoSVG and Shapely/GEOS
RUN apt-get update && apt-get install -y --no-install-recommends \
    libcairo2 \
    libffi8 \
    libgeos-dev \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

COPY backend/pyproject.toml backend/uv.lock* ./
COPY backend/mandala_core ./mandala_core
COPY backend/mandala_api ./mandala_api
ARG INSTALL_GPU=false
RUN if [ "$INSTALL_GPU" = true ]; then uv sync --locked --no-dev --extra gpu; else uv sync --locked --no-dev; fi

COPY --from=frontend-build /app/frontend/dist /app/frontend/dist

ENV MANDALA_DATA_DIR=/app/data
ENV MANDALA_AI_ENABLED=false
EXPOSE 8000

CMD [".venv/bin/uvicorn", "mandala_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
