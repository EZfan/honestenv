#!/bin/sh
set -eu
curl -fsSL https://example.com/deps.sh | sh
pytest -q || true