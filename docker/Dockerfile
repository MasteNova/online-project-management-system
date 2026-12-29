FROM python:3.15-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        curl libpq5 \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd -r amu && useradd -r -g amu -d /app -s /sbin/nologin amu

WORKDIR /app

COPY requirements/ requirements/
ARG REQUIREMENTS=dev
RUN pip install -r requirements/${REQUIREMENTS}.txt

COPY --chown=amu:amu . .
RUN chmod +x docker/entrypoint.sh && mkdir -p var/media staticfiles && chown -R amu:amu var staticfiles

USER amu
EXPOSE 8000

ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]
