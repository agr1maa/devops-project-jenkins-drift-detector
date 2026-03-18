FROM python:3.11-slim

LABEL description="Jenkins Configuration Drift Detector"
LABEL version="1.0.0"

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source
COPY . .

# Create dirs and non-root user
RUN mkdir -p baselines logs && \
    useradd -r -u 1001 driftuser && \
    chown -R driftuser:driftuser /app

USER driftuser

ENV JENKINS_MOCK=true \
    PORT=5000

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/health')"

CMD ["python3", "app.py"]
