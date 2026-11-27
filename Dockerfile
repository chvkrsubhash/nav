FROM python:3.12-slim

WORKDIR /app

# Install system dependencies if needed
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn>=21.2.0

COPY . .

# Create non-root user for Hugging Face Spaces
RUN useradd -m -u 1000 user && chown -R user:user /app
USER user

ENV MF_DEBUG=false
ENV MF_DUCKDB_MEMORY_LIMIT=4GB
ENV PORT=7860

EXPOSE 7860

CMD ["gunicorn", "--workers", "2", "--threads", "4", "--timeout", "120", "--bind", "0.0.0.0:7860", "app:app"]

