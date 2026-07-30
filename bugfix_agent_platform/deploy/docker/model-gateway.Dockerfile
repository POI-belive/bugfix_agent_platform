FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app/backend

COPY backend/pyproject.toml backend/README.md ./
COPY backend/src ./src

RUN pip install --no-cache-dir ".[sandbox]"

EXPOSE 8088

CMD ["uvicorn", "bugfix_platform.model_gateway.app:app", "--host", "0.0.0.0", "--port", "8088"]
