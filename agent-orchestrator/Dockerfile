# AI Orchestrator — Python + Java/Maven (needed: the Testing Agent runs
# `mvn test` inside the isolated workspace, so the image needs a JDK + Maven).
FROM eclipse-temurin:21-jdk
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv maven \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN python3 -m venv .venv && .venv/bin/pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD [".venv/bin/python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
