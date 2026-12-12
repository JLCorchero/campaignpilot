# Imagen del Space de Hugging Face (Docker) para la API de la demo de CampaignPilot.
# Se construye desde el paquete de `scripts/build_space.py`, que solo incluye el código,
# los escenarios y los precalculados (nunca secretos). Las claves llegan como secrets del Space.
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim

# HF Spaces ejecuta el contenedor con el uid 1000.
RUN useradd -m -u 1000 user
USER user

ENV HOME=/home/user \
    PATH=/home/user/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1 \
    UV_PYTHON_DOWNLOADS=0
WORKDIR /home/user/app

# Primero las dependencias (capa cacheable) y después el proyecto.
COPY --chown=user pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY --chown=user src ./src
COPY --chown=user eval ./eval
RUN uv sync --locked --no-dev

# El disco del Space es efímero: el contador del modo en vivo es best-effort (ADR-005).
ENV COUNTER_PATH=/tmp/campaignpilot/live_counter.json
EXPOSE 7860

# Sin cabeceras de proxy de uvicorn: la IP del cliente la decide `client_ip` con TRUSTED_PROXIES.
ENTRYPOINT []
CMD ["uvicorn", "--factory", "campaignpilot.api.main:create_production_app", \
     "--host", "0.0.0.0", "--port", "7860", "--no-proxy-headers"]
