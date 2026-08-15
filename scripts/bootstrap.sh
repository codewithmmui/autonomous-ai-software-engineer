#!/usr/bin/env bash
set -euo pipefail

python_bin="${PYTHON:-python3.12}"
"${python_bin}" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[dev]'
echo "Environment ready. Run: make test"
