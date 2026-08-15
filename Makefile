PYTHON ?= python3.12
VENV ?= .venv
BIN := $(VENV)/bin

.PHONY: install lint format typecheck test coverage run-demo api docker-up docker-down benchmark security clean

install:
	$(PYTHON) -m venv $(VENV)
	$(BIN)/python -m pip install --upgrade pip
	$(BIN)/python -m pip install -e '.[dev]'

lint:
	$(BIN)/ruff check .
	$(BIN)/ruff format --check .

format:
	$(BIN)/ruff check --fix .
	$(BIN)/ruff format .

typecheck:
	$(BIN)/mypy src

test:
	$(BIN)/pytest

coverage:
	$(BIN)/pytest --cov=ai_engineer --cov-report=term-missing --cov-report=xml

run-demo:
	$(BIN)/ai-engineer run --repo examples/sample_buggy_repo --task-file examples/sample_issue.md --provider deterministic --capture-baseline

api:
	$(BIN)/uvicorn ai_engineer.api.main:app --reload

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down

benchmark:
	$(BIN)/python scripts/benchmark.py

security:
	$(BIN)/pip-audit
	$(BIN)/python scripts/secret_scan.py

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov coverage.xml .coverage
