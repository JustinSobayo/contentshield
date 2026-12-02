# Use Python 3.10 slim image
FROM python:3.10-slim

# Set working directory
WORKDIR /app

# Install system dependencies (build tools needed for llama-cpp-python on Linux/CPU)
RUN apt-get update && apt-get install -y \
    ffmpeg \
    curl \
    build-essential \
    cmake \
    && rm -rf /var/lib/apt/lists/*

# Copy backend requirements
COPY backend/requirements.txt .

# Install Python dependencies (CPU llama.cpp inside Docker; use host+Metal for GPU)
RUN pip install --no-cache-dir -r requirements.txt

# Copy the app package and other necessary files
COPY backend/app ./app
COPY backend/policy_docs ./policy_docs
COPY backend/.env* ./
COPY models/manifest.json /models/manifest.json

# Expose port (Railway overrides this with $PORT)
EXPOSE 8000

# Start application using uvicorn
# We use the shell form to ensure $PORT expansion
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --log-level debug
