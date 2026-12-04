FROM node:24-bookworm-slim AS node_runtime

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

# Copy Node.js and npm into the Python image
COPY --from=node_runtime /usr/local/bin/node /usr/local/bin/node
COPY --from=node_runtime /usr/local/lib/node_modules /usr/local/lib/node_modules

RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx


# Copy Node.js and npm into the Python image
COPY --from=node_runtime /usr/local/bin/node /usr/local/bin/node
COPY --from=node_runtime /usr/local/lib/node_modules /usr/local/lib/node_modules

RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx


RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt-get/lists/*
    
# Install OpenClaw
RUN npm install -g openclaw@2026.11.12 --allow-scripts=openclaw

WORKDIR /app

RUN mkdir -p /app/assets

COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

COPY . /app

RUN useradd -m sandbox \
    && mkdir -p /app/output /app/logs \
    && chown -R root:root /app \
    && chmod -R go-w /app \
    && chown sandbox:sandbox /app/output /app/logs

RUN useradd -m sandbox \
    && mkdir -p /app/output /app/logs \
    && chown -R root:root /app \
    && chmod -R go-w /app \
    && chown sandbox:sandbox /app/output /app/logs

USER sandbox

CMD ["python", "Docker/runner.py"]