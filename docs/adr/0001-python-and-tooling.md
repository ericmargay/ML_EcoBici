# ADR 0001: Use Python 3.13 with uv, ruff, mypy, pytest and pre-commit

- **Status:** accepted
- **Date:** 2026-12-09
- **Milestone:** M0

## Context

Later milestones run code on Vertex AI Pipelines (KFP), Vertex AI and Dataflow (Apache Beam).
One Python version across all images avoids a class of "works on my machine" problems, so the
version is the newest that all three support. Checked on PyPI on 2026-12-09:

| Package | Latest | Declared Python | Wheels |
|---------|--------|-----------------|--------|
| apache-beam | 2.78.0 | 3.11 – 3.14 | cp311 – cp314 |
| kfp | 2.18.3 | 3.9 – 3.13 (classifiers) | pure Python |
| google-cloud-aiplatform | 2.12.0 | 3.10 – 3.15 | pure Python |

uv resolves the three together on Linux for both 3.13 and 3.14, but KFP neither declares 3.14
nor tests it: its SDK workflows in kubeflow/pipelines run on 3.11 and 3.13 only.

The same check found that `apache-beam[gcp]` requires `google-cloud-aiplatform<2`, so Beam and
the 2.x Vertex AI SDK cannot share one environment.

## Decision

- **Python 3.13** everywhere (`requires-python = ">=3.13,<3.14"`, `.python-version`).
- **uv** for environments, the lock file and the build backend.
- **ruff** for linting (including the bandit `S` rules) and formatting.
- **mypy**, strict, with the pydantic plugin.
- **pytest**, with pytest-socket so no test can reach the network, and hypothesis for property
  tests.
- **pre-commit** for the same checks before every commit.
- **pip-audit** against the lock file for known vulnerabilities.

## Alternatives considered

- **Python 3.14**: it resolves, but KFP does not claim to support it. Revisit when it does.
- **Poetry or pip-tools**: both work. uv is faster, and a single tool covers the Python
  installation, the lock and the build.
- **pyright**: equally good. mypy has the pydantic plugin and is the more familiar choice.
- **black, isort and flake8**: ruff replaces all three with one fast tool.
- **`uv audit`**: it exists in uv 0.13 but is marked experimental. pip-audit is stable.

## Consequences

- Images that run Beam (M7) and images that use the Vertex AI SDK 2.x will be separate.
- Strict typing slows the first draft a little and catches mistakes at the boundaries (pandas,
  HTTP, config) where this project is most likely to make them.
- Revisit the version when KFP declares 3.14 support.
