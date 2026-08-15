#!/usr/bin/env bash
set -euo pipefail

exec .venv/bin/uvicorn ai_engineer.api.main:app --host 0.0.0.0 --port "${PORT:-8000}"
