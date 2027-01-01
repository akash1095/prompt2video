# Local control container: web UI + SkyPilot client. No GPU needed.
FROM python:3.14-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends openssh-client rsync curl netcat-openbsd socat \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir -e ".[cloud,dev]"

COPY config ./config
COPY tests ./tests

ENV T2V_ROOT=/app \
    SKYPILOT_GLOBAL_CONFIG=/app/config/sky.yaml \
    PYTHONUNBUFFERED=1

CMD ["uvicorn", "t2v.web.app:app", "--host", "0.0.0.0", "--port", "7860"]
