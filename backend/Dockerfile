FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY pyproject.toml uv.lock README.md municipios_ibge.json ./
COPY src ./src
RUN uv sync --locked --no-dev
EXPOSE 8765
# 0.0.0.0 só vale dentro do container; o compose publica a porta apenas em 127.0.0.1.
CMD ["uv", "run", "--no-dev", "python", "-m", "radar", "api", "--host", "0.0.0.0"]
