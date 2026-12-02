.PHONY: help up down build logs restart ps test eval clean

help:
	@echo "Available commands:"
	@echo "  make up       - Start all services (PostgreSQL, Redis, API, Worker, Web) in background"
	@echo "  make down     - Stop all services"
	@echo "  make build    - Rebuild container images"
	@echo "  make logs     - Follow logs of all containers"
	@echo "  make test     - Run pytest security & unit test suites"
	@echo "  make eval     - Run automated evaluation benchmarks (eval/run_eval.py)"
	@echo "  make clean    - Remove containers, networks, and volumes"

up:
	docker compose up -d

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f

restart:
	docker compose restart

ps:
	docker compose ps

test:
	pytest tests/ -v

eval:
	python eval/run_eval.py

clean:
	docker compose down -v
