FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/spam_title_bot.db

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY spam_title_bot.py server.py ./
COPY assets ./assets

RUN mkdir -p /data && useradd --create-home --shell /bin/bash botuser && chown -R botuser:botuser /app /data
USER botuser

CMD ["python", "server.py"]
