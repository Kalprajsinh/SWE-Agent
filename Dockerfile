# Backend Dockerfile — Containerized FastAPI agent with Node.js, Python, Git & workspace
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive \
    RUNNING_IN_DOCKER=true \
    PORT=8080

# Install system dependencies: Git, build-essential, curl, ripgrep, jq, and Node.js 20
RUN apt-get update && apt-get install -y --no-install-recommends \
      git \
      curl \
      ca-certificates \
      build-essential \
      ripgrep \
      jq \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy dependency manifests first for Docker layer caching
COPY requirements.txt pyproject.toml ./

# Install python dependencies
RUN pip install --no-cache-dir -U pip setuptools wheel && \
    pip install --no-cache-dir -r requirements.txt

# Copy all application code into container
COPY . .

# Ensure workspace folder and subdirectories exist inside the container
RUN mkdir -p /app/workspace/runs

# Expose the API port
EXPOSE 8080

# Run uvicorn on all interfaces, honoring Render's dynamic $PORT
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
