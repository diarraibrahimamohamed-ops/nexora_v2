# N3XORA — raccourcis de développement et de démonstration.
#
# `make demo` est le chemin que doit suivre un relecteur : il construit l'image,
# démarre api + db + redis + nginx, attend /health, joue la passe de préparation
# et affiche l'URL à ouvrir. Aucun secret à fabriquer, aucun service à lancer à
# la main.
#
# Le reste des cibles sert au développement quotidien.

SHELL := /bin/bash
COMPOSE := docker compose
DEMO_COMPOSE := $(COMPOSE) --project-name nexora-demo --env-file .env.demo --env-file .env.demo.local -f docker-compose.yml -f docker-compose.demo.yml
DEMO_URL ?= http://localhost:8080
HEALTH_ATTEMPTS ?= 60
HEALTH_DELAY ?= 3

.DEFAULT_GOAL := help
.PHONY: help demo-env demo demo-up demo-seed demo-logs demo-down demo-reset \
        up up-full down logs test test-postgres lint

help: ## Affiche cette aide
	@grep -hE '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------------------
# Démonstration (une seule commande)
# ---------------------------------------------------------------------------

demo-env: ## Génère les secrets locaux de démonstration (ignorés par Git)
	@python backend/scripts/prepare_demo_env.py

demo: demo-env ## Démarre la pile de démonstration et affiche l'URL à ouvrir
	@echo "==> Préparation du répertoire de stockage isolé de démonstration"
	@# Le générateur .env.demo.local fixe UID/GID du conteneur à ceux de l'utilisateur local.
	@install -d -m 0770 storage-demo/uploads storage-demo/results storage-demo/temp storage-demo/african_libs \
		storage-demo/lcmsms storage-demo/offline_packages storage-demo/reference/amrfinder
	@echo "==> Construction et démarrage (api, db, redis, nginx)"
	@$(DEMO_COMPOSE) up -d --build
	@echo "==> Attente de $(DEMO_URL)/api/v1/health"
	@for i in $$(seq 1 $(HEALTH_ATTEMPTS)); do \
		if curl -fsS --max-time 3 "$(DEMO_URL)/api/v1/health" >/dev/null 2>&1; then \
			echo "    pile prête après $$i tentative(s)"; \
			break; \
		fi; \
		if [ "$$i" -eq "$(HEALTH_ATTEMPTS)" ]; then \
			echo "    /health n'a pas répondu ; journaux de l'API :" >&2; \
			$(DEMO_COMPOSE) logs --tail 80 api >&2; \
			exit 1; \
		fi; \
		sleep $(HEALTH_DELAY); \
	done
	@$(DEMO_COMPOSE) --profile demo run --rm demo-seed

demo-up: demo-env ## Démarre la pile de démonstration sans la passe de préparation
	@install -d -m 0770 storage-demo/uploads storage-demo/results storage-demo/temp storage-demo/african_libs \
		storage-demo/lcmsms storage-demo/offline_packages storage-demo/reference/amrfinder
	@$(DEMO_COMPOSE) up -d --build

demo-seed: demo-env ## Rejoue la passe de préparation (idempotente)
	@$(DEMO_COMPOSE) --profile demo run --rm demo-seed

demo-logs: demo-env ## Suit les journaux de la démonstration
	@$(DEMO_COMPOSE) logs -f --tail 100

demo-down: demo-env ## Arrête la démonstration (les données restent dans le volume)
	@$(DEMO_COMPOSE) down

demo-reset: demo-env ## Arrête la démonstration et supprime le volume PostgreSQL de démo uniquement
	@$(DEMO_COMPOSE) down -v

# ---------------------------------------------------------------------------
# Développement
# ---------------------------------------------------------------------------

up: ## Démarre le socle de développement (api, db, redis, nginx)
	@$(COMPOSE) up -d --build

up-full: ## Démarre tous les services, workers Celery et Flower compris
	@$(COMPOSE) --profile full up -d --build

down: ## Arrête les services de développement
	@$(COMPOSE) --profile full down

logs: ## Suit les journaux de développement
	@$(COMPOSE) logs -f --tail 100

test: ## Lance la suite de tests dans un conteneur API jetable (SQLite, comme la CI)
	@$(COMPOSE) up -d db redis
	@$(COMPOSE) run --rm --no-deps -e DATABASE_URL=sqlite:///./ci_nexora.db \
		-e SECRET_KEY=ci-only-secret-key-with-more-than-32-characters-2026 \
		api pytest -q

test-postgres: ## Lance la suite contre le PostgreSQL réel du compose
	@$(COMPOSE) up -d db redis
	@$(COMPOSE) run --rm --no-deps api pytest -q tests/test_research_postgres_gate.py

lint: ## Vérifie le style Python si ruff est installé
	@command -v ruff >/dev/null 2>&1 \
		&& ruff check backend/app backend/tests \
		|| echo "ruff absent : installer avec 'pip install ruff' (facultatif)"
