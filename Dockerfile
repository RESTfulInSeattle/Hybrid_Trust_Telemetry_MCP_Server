# syntax=docker/dockerfile:1

# ---------------------------------------------------------------------------
# Stage 1: Dependency & package builder using official uv image
# ---------------------------------------------------------------------------
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-install-project --no-dev

COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

# ---------------------------------------------------------------------------
# Stage 2: Minimal non-root runtime image
# ---------------------------------------------------------------------------
FROM python:3.12-slim-bookworm AS runtime

WORKDIR /app

# Create dedicated non-root user and read-only mount target directory
RUN groupadd --system --gid 10001 telemetry \
    && useradd --system --uid 10001 --gid telemetry --home-dir /app --shell /sbin/nologin telemetry \
    && mkdir -p /logs \
    && chown -R telemetry:telemetry /app /logs

COPY --from=builder --chown=telemetry:telemetry /app/.venv /app/.venv
COPY --from=builder --chown=telemetry:telemetry /app/src /app/src

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TELEMETRY_LOG_DIR="/logs" \
    TELEMETRY_READ_ONLY_LOGS="true" \
    MCP_TRANSPORT="sse" \
    MCP_HOST="0.0.0.0" \
    MCP_PORT="8080" \
    SECURITY_MODE="REDACTED_CLOUD"

USER telemetry

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=2)"

ENTRYPOINT ["telemetry-mcp-server"]
CMD ["--transport", "sse", "--host", "0.0.0.0", "--port", "8080"]
