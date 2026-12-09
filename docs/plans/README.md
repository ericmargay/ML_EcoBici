# Roadmap

Every milestone ends with something that can be shown. The order puts a public, working slice
online as early as possible (M2) and deepens it from there. M0 to M5 are the core; M6 to M9
follow in order of value. Each milestone has its own plan in this folder when it starts.

| | Milestone | Done when | Status |
|-|-----------|-----------|--------|
| M0 | [Foundations, no cloud](M0.md) | One command builds the demand table from real files locally, and CI is green | done |
| Preview | [Live map on GitHub Pages](preview.md) | A public URL shows each station's live state and its typical day; no forecasts | in review |
| M1 | Landing zone and data on Google Cloud | The trip history and a day of live snapshots are queryable in BigQuery | next |
| M2 | First public product, baselines only | A public URL shows forecasts and yesterday's scores | |
| M3 | The model, earned | The backtest report says by how much the model beats the baselines, per horizon, or where it does not | |
| M4 | The training pipeline | A registered model version can be traced from data snapshot to commit | |
| M5 | Continuous delivery and continuous training | A real retrain reached production through the canary with no hands, and a deliberately bad model was rolled back automatically | |
| M6 | Kubernetes and Tekton | The API and its canary run on GKE; an end-to-end test runs on a local cluster in CI | |
| M7 | Streaming | A Beam pipeline turns Pub/Sub snapshots into windowed features, tested locally and run on Dataflow | |
| M8 | Prove it is a platform | A second GBFS system is onboarded by configuration alone | |
| M9 | Release notes in plain language | A language model writes the model card paragraph; code checks every number in it | |
