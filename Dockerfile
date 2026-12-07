# Image multi-étapes : construction de la roue puis image d'exécution minimale (utilisateur non root)
FROM python:3.12-slim AS build
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir build && python -m build --wheel

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 IARD_OUTPUTS=/app/outputs MPLBACKEND=Agg
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=build /app/dist/*.whl /tmp/
RUN pip install --no-cache-dir "$(ls /tmp/*.whl)[api,dashboard,data]" && rm /tmp/*.whl
COPY configs ./configs
COPY dashboard ./dashboard
COPY .streamlit ./.streamlit
RUN useradd --create-home app && mkdir -p outputs data && chown -R app /app
USER app
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1
# par défaut : publie un tarif (pipeline simulé, config CI) puis sert l'API
CMD ["sh", "-c", "test -f outputs/LATEST || iard run --config configs/ci.yaml --name docker; uvicorn iard_pricing.api.app:app --host 0.0.0.0 --port 8000"]
