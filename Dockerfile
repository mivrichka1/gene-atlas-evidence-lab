FROM node:22-bookworm-slim AS frontend
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 ATLAS_DATA_DIR=/data ATLAS_MODEL_DIR=/models/e5 HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1
WORKDIR /app
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock
COPY scripts/download_model.py scripts/download_model.py
RUN python scripts/download_model.py
COPY . .
COPY --from=frontend /frontend/dist frontend/dist
RUN useradd --uid 10001 --create-home atlas && mkdir -p /data && chown -R atlas:atlas /data /models
USER atlas
EXPOSE 8520
CMD ["uvicorn","gene_atlas.app:app","--host","0.0.0.0","--port","8520","--no-access-log"]
