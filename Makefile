.PHONY: up down logs ps migrate shell test test-backend lint fmt build sandbox-images

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=200

ps:
	docker compose ps

migrate:
	docker compose run --rm backend python manage.py migrate --noinput

shell:
	docker compose run --rm backend python manage.py shell

test-backend:
	docker compose run --rm -e DJANGO_SETTINGS_MODULE=config.settings.test backend pytest

test: test-backend

lint:
	docker compose run --rm backend ruff check .
	docker compose run --rm backend black --check .

fmt:
	docker compose run --rm backend ruff check --fix .
	docker compose run --rm backend black .

build:
	docker compose build

sandbox-images:
	docker build -t codepulseai/test-python:local -f sandbox/Dockerfile.python sandbox/python
	docker build -t codepulseai/test-node:local -f sandbox/Dockerfile.node sandbox/node
