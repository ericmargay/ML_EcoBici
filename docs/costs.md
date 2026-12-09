# What it costs to run (draft)

**Status on 2026-12-09: nothing runs in the cloud yet, so the cost is zero.** The preview
map ([ADR 0006](adr/0006-preview-site-on-github-pages.md)) is served by GitHub Pages, at no
cost.

This draft estimates the monthly bill of the planned system. The prices were read on 2026-12-09
from the official pricing pages linked at the end, in USD, for **us-central1**. Each figure is
checked again on its pricing page before the resource it prices is created, and each new
always-on resource is announced with its monthly figure before it is created.

- **Region.** us-central1 is provisional: the region ADR comes in M1. The Mexico region
  (northamerica-south1) is not an option. On the locations pages read on 2026-12-09, it does
  not list Vertex AI Pipelines, Experiments, Model Registry or custom training, nor Cloud
  Scheduler. Its prices are also about 9 % higher.
- **Budget.** An alert threshold of USD 100 a month, with alerts at 50 %, 90 % and 100 %.
  Terraform creates it in M1.

## Always on (planned for M1 and M2)

Two configurations, because the first one alone crosses the budget threshold:

| Resource | A: comfortable | B: lean | Notes |
|----------|---------------:|--------:|-------|
| Cloud SQL for PostgreSQL (online store), 10 GiB SSD | **$51.0** (1 dedicated vCPU, 3.75 GiB) | **$27.3** (db-g1-small, shared vCPU, 1.7 GiB) | HA would double compute and storage |
| API on Cloud Run, 1 vCPU / 512 MiB, one instance always warm | **$44.7** (instance-based billing, CPU always on) | **~$16** (request-based; an idle warm instance costs $9.86, plus traffic) | A: no cold start, and CPU between requests (needed for the WebSocket push in M5) |
| Collector: Cloud Scheduler → Cloud Run, once a minute, ~3 s per call | $3.3 | $3.3 | Inside the free tier if alone. As a Cloud Run *job* it would be ~$50 (one-minute minimum per run), so M1 uses a service |
| Batch forecast job every 5 minutes, 60 s, 1 vCPU / 2 GiB | $11.6 | $11.6 | |
| BigQuery (snapshots, history, forecasts, scores) | ~$1 | ~$1 | 10 GiB storage and 1 TiB of queries a month are free |
| Pub/Sub (~7 GB of station status a month, plus a BigQuery subscription) | <$1 | <$1 | First 10 GiB of throughput free; the BigQuery subscription costs $50/TiB |
| Cloud Storage (raw snapshots, ~0.35 GB a month) | <$1 | <$1 | 5 GB-month free in us-central1 |
| Artifact Registry, Secret Manager, Cloud Scheduler, Logging | <$1 | <$1 | Within or near their free tiers at this scale |
| **Total** | **≈ $114** | **≈ $62** | |

With A, the core alone crosses the USD 100 threshold. Either raise the threshold or start with B
and move to A when the WebSocket channel (M5) needs it. The choice is made, and recorded in an
ADR, before M1 creates anything.

## Extras billed by the hour (switched off when not demonstrated)

A `make` target will turn these off and on, when they exist (GKE in M6, Dataflow in M7).

| Resource | Monthly if left on | Notes |
|----------|-------------------:|-------|
| GKE Autopilot, two pods of 0.25 vCPU / 0.5 GiB | ~$20 | The $74.40 monthly credit covers one cluster's management fee |
| GKE Standard, zonal, e2-small + e2-medium nodes | ~$39 | Same credit applies |
| Dataflow streaming, one worker of 1 vCPU / 3.75 GB | ~$61 + Streaming Engine | **The default streaming worker (4 vCPU / 15 GB) would be ~$242**; the worker size must be set explicitly |

## Paid per use

| Item | Estimate | Notes |
|------|---------:|-------|
| Vertex AI Pipelines | ~$5.5 a month | $0.03 a run + compute: 30 runs × 6 steps × 10 min on e2-standard-4 ($0.154/h) |
| Egress to the internet (the public map) | ~$1 per 10 GiB | Premium tier, North America, after the first free GiB |
| Language model on Vertex AI (M9) | priced in M9 | A few calls per evaluated challenger |

## Sources (read on 2026-12-09)

[Cloud Run](https://cloud.google.com/run/pricing) ·
[Cloud SQL](https://cloud.google.com/sql/pricing) ·
[BigQuery](https://cloud.google.com/bigquery/pricing) ·
[Cloud Storage](https://cloud.google.com/storage/pricing) ·
[Pub/Sub](https://cloud.google.com/pubsub/pricing) ·
[Artifact Registry](https://cloud.google.com/artifact-registry/pricing) ·
[Cloud Scheduler](https://cloud.google.com/scheduler/pricing) ·
[Secret Manager](https://cloud.google.com/secret-manager/pricing) ·
[Logging and Monitoring](https://cloud.google.com/stackdriver/pricing) ·
[GKE](https://cloud.google.com/kubernetes-engine/pricing) ·
[Dataflow](https://cloud.google.com/dataflow/pricing) ·
[Vertex AI](https://cloud.google.com/vertex-ai/pricing) ·
[Network](https://cloud.google.com/vpc/network-pricing) ·
[Locations: Vertex AI](https://cloud.google.com/vertex-ai/docs/general/locations),
[Cloud Scheduler](https://cloud.google.com/scheduler/docs/locations)

**Still to confirm before M1:**
- whether budget alerts are free (the budgets page does not say);
- the one-minute minimum billed per Cloud Run job execution;
- the Streaming Engine usage of a small Dataflow job, which can only be measured by running it.
