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

.PHONY: collector-start
collector-start: ## Record live snapshots in the background, into $(COLLECTOR_DATA)
	@mkdir -p "$(COLLECTOR_DATA)"
	@if [ -f "$(COLLECTOR_DATA)/collector.pid" ] && kill -0 "$$(cat "$(COLLECTOR_DATA)/collector.pid")" 2>/dev/null; then \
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
	@if [ -f "$(COLLECTOR_DATA)/collector.pid" ] && kill -0 "$$(cat "$(COLLECTOR_DATA)/collector.pid")" 2>/dev/null; then \
		echo "running (pid $$(cat "$(COLLECTOR_DATA)/collector.pid"))"; else echo "not running"; fi
	@echo "station_status snapshots: $$(find "$(COLLECTOR_DATA)/raw/gbfs" -name 'station_status-*' 2>/dev/null | wc -l | tr -d ' ')"
	@tail -n 2 "$(COLLECTOR_DATA)/collector.log" 2>/dev/null || true

# ---------------------------------------------------------------- container

.PHONY: docker-build
docker-build: ## Build the image
	docker build -t $(IMAGE) .

.PHONY: docker-collector
docker-collector: ## Run the collector in Docker instead (restarts with Docker), into $(COLLECTOR_DATA)
	docker run -d --name habra-collector --restart unless-stopped \
		-v "$(COLLECTOR_DATA):/data" $(IMAGE) gbfs collect --system $(SYSTEM)
