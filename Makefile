COMPOSE := docker compose
# Keeps __pycache__ out of python/, which is copied into the IPM package as it is.
export PYTHONDONTWRITEBYTECODE := 1

.PHONY: up down ps logs reset bootstrap update ipm unit smoke check

up: ## start SCO and the web gateway
	$(COMPOSE) up -d

down: ## stop the stack, keep data
	$(COMPOSE) down

ps:
	$(COMPOSE) ps

logs:
	$(COMPOSE) logs -f --tail=100

reset: ## stop the stack and delete its data volume
	$(COMPOSE) down -v

bootstrap: ## fetch the dataset, compile classes, load data (safe to repeat)
	bash scripts/bootstrap.sh

update: ## take new code into a stack that has data: restart, recompile, keep the volume and the decisions
	$(COMPOSE) down
	$(COMPOSE) up -d
	bash scripts/bootstrap.sh

ipm: ## alternative to bootstrap: install as an IPM package (restores IPM from the image first)
	bash scripts/ipm-install.sh

smoke: ## REST smoke tests against the running, bootstrapped stack
	python3 -m unittest discover -s tests/smoke

unit: ## ObjectScript unit tests inside the running SCO container
	bash scripts/test-iris.sh

check: ## everything: compose file, unit tests, smoke tests (needs: make up && make bootstrap)
	$(COMPOSE) config -q
	python3 -m unittest discover -s tests/python
	bash scripts/test-iris.sh
	python3 -m unittest discover -s tests/smoke
