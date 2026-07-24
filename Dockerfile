FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN addgroup --system forgeserve && adduser --system --ingroup forgeserve forgeserve

COPY pyproject.toml README.md ./
COPY src ./src
COPY migrations ./migrations
COPY scripts ./scripts
COPY alembic.ini ./

RUN pip install --upgrade pip && pip install .

USER forgeserve
EXPOSE 8000

CMD ["uvicorn", "forgeserve.main:app", "--host", "0.0.0.0", "--port", "8000"]
