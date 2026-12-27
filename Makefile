.PHONY: install dev test lint bench demo docker docker-up clean

install:        ## Create venv and install dev dependencies
	python3 -m venv .venv
	.venv/bin/pip install -r requirements-dev.txt

dev:            ## Run the app with auto-reload (http://localhost:8000)
	.venv/bin/uvicorn app.main:app --reload --port 8000

test:           ## Run the test suite
	.venv/bin/pytest -q

lint:           ## Lint with ruff
	.venv/bin/ruff check app tests scripts

bench:          ## Measure real latency (in-process, offline)
	.venv/bin/python scripts/benchmark.py

demo:           ## Curl walkthrough against a running server
	bash scripts/demo.sh

docker:         ## Build the Docker image
	docker build -t docmind-ai .

docker-up:      ## API + Redis + Postgres/pgvector via compose
	docker compose up --build

clean:
	rm -rf .pytest_cache .ruff_cache **/__pycache__
