FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.lock.txt /app/requirements.lock.txt
RUN pip install --no-cache-dir -r /app/requirements.lock.txt

COPY app /app/app

RUN useradd --create-home --uid 10002 sarathi-bot \
    && chown -R sarathi-bot:sarathi-bot /app

USER sarathi-bot
EXPOSE 3978

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3978/health/live', timeout=3)"

CMD ["python", "-m", "app.main"]
