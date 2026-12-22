# ---------- Backend: Flask REST API ----------
FROM python:3.12-slim

# No .pyc files, and print logs immediately (so `docker logs` / `kubectl logs` show them)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Copy requirements first so this layer is cached when only the code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# Run as a non-root user (security best practice)
RUN useradd --create-home appuser
USER appuser

EXPOSE 5000

# Docker marks the container unhealthy if /api/health stops answering
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/api/health')" || exit 1

# gunicorn = production web server (Flask's built-in server is for development only).
# --preload runs init_db() once before the 2 workers start, so they never race to create the table.
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--threads", "4", "--access-logfile", "-", "--preload", "app:app"]
