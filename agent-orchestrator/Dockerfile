FROM eclipse-temurin:21-jdk

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-venv maven \
    && rm -rf /var/lib/apt/lists/*

COPY agent-orchestrator/requirements.txt ./requirements.txt

RUN python3 -m venv .venv \
    && .venv/bin/pip install --no-cache-dir -r requirements.txt

COPY agent-orchestrator/ ./
COPY url-shortener/ /app/url-shortener/

EXPOSE 8000

CMD ["sh", "-c", ".venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]