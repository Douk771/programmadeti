# Сайт programmadeti.ru: только стандартная библиотека Python, зависимостей нет.
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOST=0.0.0.0 \
    PORT=8000 \
    STATE_DIR=/state

WORKDIR /app
COPY server.py render.py ./
COPY content ./content
COPY admin ./admin
COPY public ./public

# /state — том с наполнением из админки, загруженными картинками и заявками.
RUN useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin app \
 && mkdir -p /state && chown app /state
USER app
VOLUME /state

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import sys,urllib.request as u; sys.exit(0 if u.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"]

CMD ["python", "server.py"]
