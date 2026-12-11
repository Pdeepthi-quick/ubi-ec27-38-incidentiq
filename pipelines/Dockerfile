# Image for the data pipeline: a job that runs once and then stops.
# Build from the project folder: docker build -f pipelines/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pipelines/requirements.txt pipelines/requirements.txt
RUN pip install -r pipelines/requirements.txt

COPY pipelines ./pipelines

# data/ belongs to appuser, so the volume mounted there is writable.
RUN useradd --create-home appuser \
    && mkdir -p data \
    && chown appuser:appuser data
USER appuser

# Bronze -> Silver -> Gold -> anomalies -> quality checks, then load the
# results into PostgreSQL and group anomaly windows into incidents.
# Every step is idempotent, so running the job again is safe.
CMD ["sh", "-c", "python -m pipelines.run_pipeline && python -m pipelines.load_to_db && python -m pipelines.create_incidents"]