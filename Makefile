COMPOSE ?= docker compose
.PHONY: help create-env build start up down rebuild full migrate logs logs-bot shell ps test lint format

help:
	@echo "make create-env | build | start | up | down | rebuild | full | migrate | logs | logs-bot | shell | ps | test | lint | format"

create-env:
	@test -e .env || install -m 600 deploy/.env.template .env

build:
	$(COMPOSE) build

start rebuild:
	$(COMPOSE) up --build -d

full: start
	$(MAKE) logs

up:
	$(COMPOSE) up -d

down:
	$(COMPOSE) down --remove-orphans

migrate:
	$(COMPOSE) run --rm migrate alembic $(or $(ARGS),upgrade head)

logs:
	$(COMPOSE) logs -f --tail=200

logs-bot:
	$(COMPOSE) logs -f --tail=200 bot

shell:
	$(COMPOSE) exec bot sh

ps:
	$(COMPOSE) ps

test:
	uv run --locked pytest -q

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .

format:
	uv run --locked ruff check --fix .
	uv run --locked ruff format .
