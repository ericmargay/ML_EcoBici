# One entry point for what a developer runs. `make` lists the targets.
# Nothing here needs cloud credentials.

SHELL := /bin/bash
.DEFAULT_GOAL := help

SYSTEM ?= ecobici_cdmx
FROM ?= 2026-08
TO ?= 2026-11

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
ci: lint typecheck test audit ## What CI runs locally (CI also scans for secrets)

# ---------------------------------------------------------------- data

.PHONY: demand
demand: ## Build the demand table from real trip files: make demand FROM=2026-08 TO=2026-11
	uv run habra trips build-demand --system $(SYSTEM) --from $(FROM) --to $(TO)
