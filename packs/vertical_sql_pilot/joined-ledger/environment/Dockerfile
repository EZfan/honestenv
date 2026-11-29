FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
RUN apt-get update && apt-get install -y --no-install-recommends sqlite3 jq && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home agent
WORKDIR /app
COPY --chown=agent:agent ledger.sqlite /app/ledger.sqlite
RUN chown agent:agent /app
