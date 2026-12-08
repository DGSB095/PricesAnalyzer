FROM python:3.13-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PLAYWRIGHT_BROWSERS_PATH=/opt/chromium
WORKDIR /app
COPY pyproject.toml ./
COPY prices_analyzer ./prices_analyzer
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --no-cache-dir . \
    && python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home app \
    && install -d -o app -g app /data \
    && touch /data/.volume-initialized \
    && chown app:app /data/.volume-initialized
USER app
CMD ["python", "-m", "prices_analyzer.server", "serve", "--host", "0.0.0.0"]
