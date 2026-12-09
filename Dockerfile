# syntax=docker/dockerfile:1
# One image for the platform's Python commands; the command picks the job, for example:
#   docker run -v "$HOME/habra-bici-data:/data" habra-bici gbfs collect --system ecobici_cdmx
# Base images are pinned by digest; Dependabot proposes updates.

FROM ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af AS uv

# ---------------------------------------------------------------- build: a virtualenv in /opt/venv
FROM python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
# Dependencies first, in their own layer, so a code change does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY README.md LICENSE ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

# ---------------------------------------------------------------- runtime: no uv, no build tools
FROM python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS runtime
RUN useradd --create-home --uid 10001 habra \
    && mkdir /data \
    && chown habra /data
COPY --from=build /opt/venv /opt/venv
COPY systems /app/systems
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    HABRA_SYSTEMS_DIR=/app/systems \
    HABRA_DATA_DIR=/data
WORKDIR /app
USER habra
ENTRYPOINT ["habra"]
CMD ["--help"]
