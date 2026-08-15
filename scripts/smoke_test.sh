#!/usr/bin/env bash
set -euo pipefail

base_url="${AI_ENGINEER_URL:-http://127.0.0.1:8000}"
curl --fail --silent "${base_url}/health"
curl --fail --silent "${base_url}/metrics" >/dev/null
echo "API smoke test passed"
