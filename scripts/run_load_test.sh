#!/usr/bin/env sh
set -eu

: "${FORGESERVE_API_KEY:?Set FORGESERVE_API_KEY before running the load test}"
locust -f tests/load/locustfile.py --host "${FORGESERVE_HOST:-http://localhost:8000}" "$@"
