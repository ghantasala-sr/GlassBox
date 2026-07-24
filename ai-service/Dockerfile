# Glassbox AI service image.
# Small, single-stage, and explicit — a reviewer can read the whole build.

FROM python:3.11-slim

# Don't buffer stdout/stderr so JSON logs appear in `docker logs` immediately;
# don't write .pyc files in the container.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Install dependencies first so this layer is cached across code changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the service source.
COPY ai-service/ ./

# Run as a non-root user for a smaller attack surface.
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

# Single worker: telemetry providers are process-global and one worker keeps
# the metric/trace/log pipeline simple and easy to reason about for the demo.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
