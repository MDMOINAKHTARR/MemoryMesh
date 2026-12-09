FROM python:3.11-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.28 /uv /usr/local/bin/uv
WORKDIR /opt/memorymesh

ENV PYTHONUNBUFFERED=1 \
    HF_HOME=/opt/memorymesh-models \
    LLM_PROVIDER=none \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1

COPY backend/pyproject.toml backend/pyproject.toml
RUN uv pip install --system --no-cache --torch-backend cpu -r backend/pyproject.toml

COPY backend/app backend/app
COPY backend/engine.yaml backend/engine.yaml
COPY backend/prompts backend/prompts
COPY backend/data/demo_world.json backend/data/demo_world.json
COPY benchmarks benchmarks

WORKDIR /opt/memorymesh/backend
RUN DB_PATH=/opt/memorymesh/example.db python -m app.build_demo

ENV HF_HUB_OFFLINE=1 \
    MEMORYMESH_HOSTED_DEMO=1 \
    DB_PATH=/tmp/memorymesh-demo.db \
    CACHE_DIR=/tmp/memorymesh-llm-cache

EXPOSE 80
CMD ["sh", "-c", "cp /opt/memorymesh/example.db \"$DB_PATH\" && exec python -m uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-80}\""]
