# 等级评审材料自动生成与校验系统
FROM python:3.11-slim

# Install uv package manager
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Set working directory
WORKDIR /app

# Copy dependency files
COPY requirements.txt .

# Install dependencies using uv
RUN uv pip install --system -r requirements.txt

# Copy application code
COPY src/ ./src/
COPY templates/ ./templates/
COPY data/ ./data/
COPY docs/ ./docs/

# Create necessary directories
RUN mkdir -p /root/.hospital_accreditation

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

# Default command - run CLI help
CMD ["python", "-m", "src.cli", "--help"]