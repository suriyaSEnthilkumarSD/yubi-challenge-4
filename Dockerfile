FROM python:3.11.9-slim

WORKDIR /app

COPY pyproject.toml .
RUN pip install --no-cache-dir --upgrade pip==24.2 && \
    pip install --no-cache-dir ".[dev]"

COPY policies.yaml .
COPY src/ ./src/
COPY tests/ ./tests/

CMD ["sh", "-c", "pytest -q && python -m src.main"]