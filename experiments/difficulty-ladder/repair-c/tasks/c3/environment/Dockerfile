FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
RUN useradd --create-home agent && mkdir -p /app && chown agent:agent /app
ENV PYTHONHASHSEED=0
WORKDIR /app
COPY generate.py program.py SPEC.md /tmp/build/
COPY tests/public_smoke.py /tmp/build/tests/public_smoke.py
RUN python /tmp/build/generate.py && rm -rf /tmp/build && chown -R agent:agent /app
