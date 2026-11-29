FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
RUN useradd --create-home agent
WORKDIR /app
COPY --chown=agent:agent query.sql /app/query.sql
COPY --chown=agent:agent generate.py /app/generate.py
RUN python3 /app/generate.py /app/events.sqlite && chown -R agent:agent /app
