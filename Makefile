COMPOSE ?= docker compose

.PHONY: up down ps logs seed evals break-payments break-inventory clear-all mock-llm-up mock-llm-down

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

ps:
	$(COMPOSE) ps

logs:
	$(COMPOSE) logs -f --tail=60

seed:
	curl -s -X POST http://localhost:8090/api/demo/seed | python3 -m json.tool

evals:
	python3 evals/run_evals.py

break-payments:
	$(COMPOSE) exec -T payments python -m app.inject payments db_latency 3

break-inventory:
	$(COMPOSE) exec -T inventory python -m app.inject inventory crash

clear-all:
	-$(COMPOSE) exec -T payments python -m app.inject payments clear
	-$(COMPOSE) exec -T inventory python -m app.inject inventory clear
	-$(COMPOSE) exec -T gateway python -m app.inject gateway clear
	-$(COMPOSE) exec -T orders python -m app.inject orders clear
	-$(COMPOSE) exec -T web python -m app.inject web clear

mock-llm-up:
	$(COMPOSE) -f docker-compose.yml -f docker-compose.mock-llm.yml up -d --build mock-llm backend

mock-llm-down:
	$(COMPOSE) -f docker-compose.yml -f docker-compose.mock-llm.yml rm -sf mock-llm
	$(COMPOSE) up -d backend
