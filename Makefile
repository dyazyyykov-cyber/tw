.PHONY: install format lint test mock app dev

install:
	python -m pip install -e .[dev]

format:
	black app mock_server tests

lint:
	ruff check app mock_server tests

test:
	PYTHONPATH=. pytest -q

mock:
	PYTHONPATH=. python -m mock_server.server

app:
	PYTHONPATH=. python -m app.main --accounts accounts.json --config platform_config.yaml

dev:
	docker compose up --build
