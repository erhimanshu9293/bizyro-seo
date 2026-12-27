FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && playwright install --with-deps chromium

COPY . .

# Default entrypoint runs a scheduled shift slot passed via --args="--job=kickoff"
ENTRYPOINT ["python", "-m", "app.scheduler.gcp_runner"]
CMD ["--job=kickoff"]
