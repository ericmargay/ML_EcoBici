# Architecture decision records

One file per decision: context, decision, alternatives, consequences
([template](0000-template.md)). A decision is reopened only with a reason, by a new ADR that
supersedes the old one.

| ADR | Decision | Status |
|-----|----------|--------|
| [0001](0001-python-and-tooling.md) | Python 3.13 with uv, ruff, mypy (strict), pytest, pre-commit | accepted |
| [0002](0002-runs-without-the-cloud.md) | Everything runs offline; storage and messaging behind small interfaces | accepted |
| [0003](0003-trip-history-ingestion.md) | Read trip files by position, never load rider columns, publish only aggregates | accepted |
| [0004](0004-first-forecast-and-baselines.md) | Forecast demand, combine with live state; baselines ship first and stay | accepted |
| [0005](0005-gbfs-collector.md) | Poll each feed at most once a minute; keep every snapshot raw | accepted |
| [0006](0006-preview-site-on-github-pages.md) | Publish a static preview map on GitHub Pages before the forecasts exist | accepted |

Decisions already taken that get their ADR in the milestone that implements them, after the
facts they depend on (regions, prices, APIs) are checked again:

| Topic | Milestone |
|-------|-----------|
| Region (the Mexico region lacks the Vertex AI features this project needs) | M1 |
| Terraform with remote state, least-privilege service accounts, Workload Identity Federation | M1 |
| BigQuery as the warehouse and Cloud SQL (PostgreSQL + PostGIS) as the online store | M1 |
| One feature library for training, batch scoring and online serving | M2 |
| Serving: FastAPI on Cloud Run (and GKE); batch versus online, with measured numbers | M2 |
| Front end for the full product: report card, system health, WebSocket updates (stack and hosting of the preview: ADR 0006) | M2, M5 |
| Promotion gate and scenario suite | M3 |
| Orchestration with Vertex AI Pipelines, and when Airflow would be the better choice | M4 |
| Release by canary (blue/green as the alternative) | M5 |
| Continuous training triggers, cool-down and weekly cap | M5 |
| GitHub Actions as the main line, Tekton on the cluster | M6 |
