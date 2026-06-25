# ── Stage 1: Dependencies ──────────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /app

# Install only runtime dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# ── Stage 2: Runtime ───────────────────────────────────────────────────────
FROM python:3.11-slim

WORKDIR /app

# Create non-root user
RUN groupadd -r queuestorm && useradd -r -g queuestorm -d /app -s /bin/false queuestorm

# Copy installed packages from builder
COPY --from=builder /root/.local /root/.local

# Copy application code
COPY app/ app/

# Ensure scripts in local bin are on PATH
ENV PATH=/root/.local/bin:$PATH

# Switch to non-root user
USER queuestorm

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; resp = urllib.request.urlopen('http://localhost:8000/health'); exit(0 if resp.getcode() == 200 else 1)"

EXPOSE 8000

# Run with uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
