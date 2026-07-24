.PHONY: install lint test run up down migrate seed load-test

install:
	python -m pip install -e ".[dev]"

lint:
	ruff check src tests
	ruff format --check src tests
	mypy src

test:
	pytest --cov=forgeserve --cov-report=term-missing

run:
	uvicorn forgeserve.main:app --reload --host 0.0.0.0 --port 8000

up:
	docker compose up --build -d

down:
	docker compose down

migrate:
	alembic upgrade head

seed:
	python scripts/seed_database.py

load-test:
	locust -f tests/load/locustfile.py --host http://localhost:8000
