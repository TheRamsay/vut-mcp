# HTTP MCP server for a container host (Coolify). Credentials come from the
# environment; /data holds the SQLite cache (notes, dismissals, change history)
# and the .env the client rewrites with refreshed session cookies.
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev
RUN useradd --uid 10001 --create-home vut && mkdir -p /data && chown vut /data
USER vut
WORKDIR /data
ENV PATH=/opt/venv/bin:$PATH VUT_CACHE_PATH=/data/cache.sqlite3 TZ=Europe/Prague
VOLUME /data
EXPOSE 8000
# Requires $VUT_MCP_TOKEN (32+ chars). Auth is enforced on every request.
CMD ["vut-mcp", "--http", "0.0.0.0:8000", "--allow-remote"]
