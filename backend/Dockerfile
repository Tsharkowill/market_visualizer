FROM python:3.12-slim

WORKDIR /app

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy project definition and install dependencies
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Copy application source
COPY src/ ./src/

ENV API_PORT=8000
EXPOSE ${API_PORT}

CMD uv run --frozen --no-dev uvicorn market_visualizer.main:app --host 0.0.0.0 --port ${API_PORT}
