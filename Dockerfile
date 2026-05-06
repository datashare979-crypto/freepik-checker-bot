FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --upgrade pip \
 && pip install . \
 && python -m playwright install chromium \
 && python -m playwright install-deps

# TELEGRAM_BOT_TOKEN harus di-set saat runtime, mis:
#   docker run --rm -e TELEGRAM_BOT_TOKEN=xxx ghcr.io/<you>/freepik-checker-bot
CMD ["freepik-checker-bot"]
