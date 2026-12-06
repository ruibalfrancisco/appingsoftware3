FROM python:3.12-slim

# uv instala exactamente lo que dice uv.lock (mismas versiones en local, CI y Railway).
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Primero solo las dependencias: esta capa se reutiliza mientras no cambie uv.lock.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY . .

# La imagen queda atada a su commit: el CI pasa VERSION y COMMIT, y /health los informa
# (app/build_info.py). Sin COMMIT no se toca el archivo: `railway up` sube uno propio.
ARG VERSION=""
ARG COMMIT=""
RUN if [ -n "$COMMIT" ]; then \
      printf '{"version": "%s", "commit": "%s"}\n' "$VERSION" "$COMMIT" > build_info.json; \
    fi

# Sin privilegios de root en el contenedor.
RUN useradd --create-home --uid 10001 api && chown -R api /app
USER api

# Railway define PORT. --proxy-headers porque Railway termina HTTPS antes de la app.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
