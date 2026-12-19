# One image for the web API, the ingestion worker and the processing worker.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLBACKEND=Agg
WORKDIR /app/backend
COPY backend/requirements.txt backend/requirements-worker.txt ./
RUN pip install --no-cache-dir -r requirements-worker.txt
COPY backend/ /app/backend/
COPY frontend/ /app/frontend/
COPY data/ /app/data/
RUN useradd --create-home algasat && chown -R algasat /app
USER algasat
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=5 CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=4)" || exit 1
