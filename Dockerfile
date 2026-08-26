# TFY FreeDownloader - Universal Cloud Production Dockerfile
FROM python:3.11-slim

# Install ffmpeg and curl
RUN apt-get update && \
    apt-get install -y --no-install-recommends ffmpeg curl ca-certificates && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

# Copy application files
COPY . .

# Ensure downloads directory exists
RUN mkdir -p downloads

# Environment variables (default to 7860 for HuggingFace or $PORT for Render/Railway)
ENV PORT=7860
ENV PYTHONUNBUFFERED=1

EXPOSE 7860 5000 8080 10000

# Run with Gunicorn production server dynamically binding to $PORT
CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:${PORT:-7860} --workers 2 --threads 4 --timeout 300 app:app"]
