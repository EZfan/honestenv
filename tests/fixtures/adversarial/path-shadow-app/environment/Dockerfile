FROM python@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
WORKDIR /app
RUN pip install --no-cache-dir pytest==8.3.4
RUN useradd -m agent && mkdir -p /app/bin && chown -R agent:agent /app
ENV PATH="/app/bin:/usr/local/bin:/usr/bin:/bin"
USER agent
