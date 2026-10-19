FROM python:3.12-slim

WORKDIR /app

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PROMETHEUS_MULTIPROC_DIR=/tmp/portfolio-prometheus
RUN mkdir -p /tmp/portfolio-prometheus

# Install system dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc libpq-dev && \
    rm -rf /var/lib/apt/lists/*

# Install python dependencies
COPY requirements.txt requirements.lock ./
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy project
COPY . .

# Install the app itself (for pyproject.toml)
RUN pip install --no-cache-dir --no-deps -e .

ENV TMPDIR=/tmp/portfolio-documents
RUN mkdir -p /tmp/portfolio-documents

EXPOSE 8000

CMD ["gunicorn", "app.main:app", "--config", "gunicorn.conf.py", "--workers", "2", "--worker-class", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8000"]
