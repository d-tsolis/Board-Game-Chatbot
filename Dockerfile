FROM python:3.10-slim

WORKDIR /app

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Copy and install dependencies
COPY requirements.docker.txt .
RUN pip install --upgrade pip
RUN pip install --no-cache-dir -r requirements.docker.txt

# Copy project source code
COPY backend/ ./backend/
COPY ingestion/ ./ingestion/
COPY ui/ ./ui/
COPY scripts/ ./scripts/

# Expose port
EXPOSE 8000

# Default command (LOG_LEVEL env var can be overridden in docker-compose.yml)
CMD sh -c "uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --log-level ${LOG_LEVEL:-info}"

