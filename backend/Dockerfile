# Image for the FastAPI backend.
# Build from the project folder: docker build -f backend/Dockerfile .
FROM python:3.12-slim

# No .pyc files, print logs straight away, no pip cache in the image.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Requirements first: Docker reuses this slow layer until they change.
COPY backend/requirements.txt .
RUN pip install -r requirements.txt

COPY backend/app ./app

# Run as a normal user, not root, so a bug cannot change the image.
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

# Create or update the demo users, then start the API.
CMD ["sh", "-c", "python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]