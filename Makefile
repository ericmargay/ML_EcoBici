# One entry point for what a developer runs. `make` lists the targets.
# Nothing here needs cloud credentials.

SHELL := /bin/bash
.DEFAULT_GOAL := help

SYSTEM ?= ecobici_cdmx
FROM ?= 2026-08
TO ?= 2026-11
# Live snapshots cannot be downloaded again later, so the long-running local collector keeps them
# outside the repository, where `git clean -x` cannot reach them.
COLLECTOR_DATA ?= $(HOME)/habra-bici-data
IMAGE ?= habra-bici:dev
DOCKER ?= docker
CONTAINER := habra-collector
# Exactly one poller at a time, whichever way it runs: two would double the requests per minute.
pid_alive = [ -f "$(COLLECTOR_DATA)/collector.pid" ] && kill -0 "$$(cat "$(COLLECTOR_DATA)/collector.pid")" 2>/dev/null
container_alive = [ -n "$$($(DOCKER) ps -q --filter name=^$(CONTAINER)$$ 2>/dev/null)" ]

.PHONY: help
help: ## List the targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-18s %s\n", $$1, $$2}'

# ---------------------------------------------------------------- development

.PHONY: setup
setup: ## Install the locked dependencies and the git hooks
	uv sync --locked
	uv run pre-commit install

.PHONY: fmt
fmt: ## Format the code and apply safe lint fixes
	uv run ruff format src tests
	uv run ruff check --fix src tests

.PHONY: lint
lint: ## Lint, and check formatting
	uv run ruff check src tests
	uv run ruff format --check src tests

.PHONY: typecheck
typecheck: ## Static types (mypy, strict)
	uv run mypy

.PHONY: test
test: ## Tests with coverage; no network, no cloud
	uv run pytest --cov --cov-report=term-missing:skip-covered

.PHONY: audit
audit: ## Known vulnerabilities in every locked dependency (pip-audit)
	uv export --locked --all-groups --no-emit-project --format requirements-txt \
		| uv run pip-audit --strict --disable-pip --require-hashes -r /dev/stdin

.PHONY: secrets
secrets: ## Scan the whole git history for secrets (gitleaks, through pre-commit)
	uv run pre-commit run gitleaks --all-files

.PHONY: ci
ci: lint typecheck test audit ## What CI runs locally (CI also scans secrets and the image)

# ---------------------------------------------------------------- data

.PHONY: demand
demand: ## Build the demand table from real trip files: make demand FROM=2026-08 TO=2026-11
	uv run habra trips build-demand --system $(SYSTEM) --from $(FROM) --to $(TO)

.PHONY: collect-once
collect-once: ## Fetch the live feeds due this minute, once, into ./data
	uv run habra gbfs collect --system $(SYSTEM) --once

# ---------------------------------------------------------------- preview site (needs Node 24)

.PHONY: web-data
web-data: ## Summarise the demand table into the files the site serves (web/public/data)
	uv run habra web export --system $(SYSTEM) --from $(FROM) --to $(TO) --out web/public/data

.PHONY: web-install
web-install: ## Install the site's locked dependencies
	cd web && npm ci

.PHONY: web-dev
web-dev: ## Run the site locally; like the real one, it reads the live feed once a minute
	cd web && npm run dev

.PHONY: web-test
web-test: ## Lint, type-check and test the site; the recorded feed is replayed
	cd web && npm run lint && npm run typecheck && npm test

.PHONY: web-build
web-build: ## Build the site into web/dist
	cd web && npm run build

.PHONY: collector-start
collector-start: ## Record live snapshots in the background, into $(COLLECTOR_DATA)
	@mkdir -p "$(COLLECTOR_DATA)"
	@if $(container_alive); then echo "the collector container is running: make docker-collector-stop first"; exit 1; fi
	@if $(pid_alive); then \
		echo "already running (pid $$(cat "$(COLLECTOR_DATA)/collector.pid"))"; \
	else \
		uv sync --locked --quiet; \
		nohup .venv/bin/habra gbfs collect --system $(SYSTEM) --data-root "$(COLLECTOR_DATA)" \
			>> "$(COLLECTOR_DATA)/collector.log" 2>&1 & echo $$! > "$(COLLECTOR_DATA)/collector.pid"; \
		echo "started (pid $$(cat "$(COLLECTOR_DATA)/collector.pid")); log: $(COLLECTOR_DATA)/collector.log"; \
	fi

.PHONY: collector-stop
collector-stop: ## Stop the background collector (it finishes the current poll first)
	@if [ -f "$(COLLECTOR_DATA)/collector.pid" ] && kill "$$(cat "$(COLLECTOR_DATA)/collector.pid")" 2>/dev/null; then \
		echo "stopped"; rm -f "$(COLLECTOR_DATA)/collector.pid"; \
	else echo "not running"; fi

.PHONY: collector-status
collector-status: ## Is the collector running, and what did it record last?
	@if $(pid_alive); then echo "background process: running (pid $$(cat "$(COLLECTOR_DATA)/collector.pid"))"; \
		else echo "background process: not running"; fi
	@if $(container_alive); then echo "container: $$($(DOCKER) ps --filter name=^$(CONTAINER)$$ --format '{{.Status}}')"; \
		else echo "container: not running"; fi
	@echo "station_status snapshots: $$(find "$(COLLECTOR_DATA)/raw/gbfs" -name 'station_status-*' 2>/dev/null | wc -l | tr -d ' ')"
	@if $(container_alive); then $(DOCKER) logs --tail 2 $(CONTAINER) 2>&1; \
		else tail -n 2 "$(COLLECTOR_DATA)/collector.log" 2>/dev/null || true; fi

# ---------------------------------------------------------------- container

.PHONY: docker-build
docker-build: ## Build the image
	$(DOCKER) build -t $(IMAGE) .

.PHONY: docker-collector
docker-collector: ## Run the collector in Docker instead (restarts with Docker), into $(COLLECTOR_DATA)
	@if $(pid_alive); then echo "the background collector is running: make collector-stop first"; exit 1; fi
	@mkdir -p "$(COLLECTOR_DATA)"
	$(DOCKER) run -d --name $(CONTAINER) --restart unless-stopped \
		--log-opt max-size=10m --log-opt max-file=3 \
		-v "$(COLLECTOR_DATA):/data" $(IMAGE) gbfs collect --system $(SYSTEM)

.PHONY: docker-collector-stop
docker-collector-stop: ## Stop and remove the collector container (it finishes the current poll first)
	$(DOCKER) stop --time 30 $(CONTAINER)
	$(DOCKER) rm $(CONTAINER)
