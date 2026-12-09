# ¿Habrá bici?

[![ci](https://github.com/ericmargay/ML_EcoBici/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ericmargay/ML_EcoBici/actions/workflows/ci.yml)

**Will there be a bike?** For every station of Ecobici, Mexico City's public bike share, this
project will give two probabilities, 15, 30 and 60 minutes from now:

- that there will be at least one bike;
- that there will be at least one free dock.

They will be shown on a public map, next to a report card that scores every forecast against
what actually happened and against two naive baselines.

> **Status: milestone M0 of 9 is done, and a preview map is public:
> [ericmargay.github.io/ML_EcoBici](https://ericmargay.github.io/ML_EcoBici/).**
>
> The map shows each station's live bikes and docks, and its typical day from the trip
> history. It shows **no forecasts yet**: they arrive in M2, with the report card. Behind it,
> the repository:
> - turns Ecobici's published trip history into a demand table, with one command;
> - records the live station feed every minute.
>
> The [roadmap](docs/plans/README.md) says what comes next.

The forecast is the first tenant of a small MLOps platform on Google Cloud. The platform
provides data contracts, one feature library for training and serving, a training pipeline, a
model registry, gated promotion, canary releases, monitoring on real outcomes and continuous
retraining. The platform is the point; the forecast is its proof.

## How it works

```mermaid
flowchart LR
    T["Monthly trip files<br/>2010 – today"] -->|"loader<br/>(never reads rider columns)"| D[("demand/1<br/>departures and arrivals<br/>per station, 5 min")]
    G["GBFS live feed"] -->|"collector<br/>once a minute"| R[("raw snapshots")]
    G -->|collector| P[["validated snapshots<br/>topic gbfs.*"]]
    D --> F["feature library"]
    P --> F
    F --> M["models<br/>baselines first"]
    M --> A["API and batch forecasts"]
    A --> W["map and report card"]
    P -. outcomes .-> S["scoring"]
    A -. forecasts .-> S
    S --> W

    classDef planned stroke-dasharray: 5 5
    class F,M,A,W,S planned
```

Solid boxes exist today. Dashed ones are planned.

**Forecasting.** History gives the expected departures and arrivals per station. The live feed
gives the bikes and docks there now. Together they give the two probabilities
([ADR 0004](docs/adr/0004-first-forecast-and-baselines.md)).

**Scoring.** The truth arrives minutes later, so every forecast is scored against it. A model
reaches production only if it beats the current one and both baselines on a time-ordered
backtest, for every horizon.

## Run it locally

You need [uv](https://docs.astral.sh/uv/) (it installs Python 3.13 by itself) and `make`. No
cloud account.

```bash
make setup         # locked dependencies and git hooks
make demand        # download Aug–Nov 2026 once (~380 MB) and build the demand table
make test          # 130 tests, all offline
make collect-once  # fetch one live snapshot into ./data
make web-data      # summarise the demand table for the site (web/public/data)
make web-dev       # run the map locally (needs Node 24; it reads the live feed)
```

`make demand` on a laptop:

```
2026-08   1,473,683 rows   1,473,638 trips       45 quarantined  public_data_web_2026-08_2.csv
2026-09   1,498,934 rows   1,498,903 trips       31 quarantined  public_data_web_2026-09.csv
2026-10   1,599,384 rows   1,599,354 trips       30 quarantined  public_data_web_2026-10.csv
2026-11   1,412,694 rows   1,412,655 trips       39 quarantined  public_data_web_2026-11.csv
wrote data/processed/ecobici_cdmx/demand/demand_5min_2026-08_2026-11.parquet
  6,897,341 rows, 677 stations, 5,931,724 departures, 5,931,800 arrivals
  complete window (UTC): 2026-08-01 06:00:00+00:00 .. 2026-11-30 06:00:00+00:00
```

Any range of months works: `make demand FROM=2022-10 TO=2023-01`. `make` lists every target.

## A tour of the platform

| Path | What it is |
|------|------------|
| [`systems/ecobici_cdmx/system.yaml`](systems/ecobici_cdmx/system.yaml) | Everything specific to Ecobici: feeds, schedules, time zone, data rules, credits. A second system gets its own folder |
| [`src/habra/trips/`](src/habra/trips/) | Trip history: catalog, cached downloads, the reader for every published layout, and the `demand/1` contract |
| [`src/habra/gbfs/`](src/habra/gbfs/) | Typed GBFS feeds, and the collector: polite polling, raw archive, validated messages |
| [`src/habra/io/`](src/habra/io/) | Storage and messaging interfaces, so everything also runs without a cloud ([ADR 0002](docs/adr/0002-runs-without-the-cloud.md)) |
| [`src/habra/web/`](src/habra/web/) | Exports what the site needs: the system's feed URLs and credits, and each station's typical day |
| [`web/`](web/) | The preview site: React, TypeScript and MapLibre, deployed to GitHub Pages ([ADR 0006](docs/adr/0006-preview-site-on-github-pages.md)) |
| [`tests/`](tests/) | Unit, property and end-to-end tests; the network is blocked, and recorded responses are replayed |
| [`docs/adr/`](docs/adr/) | Architecture decisions: context, decision, alternatives, consequences |
| [`docs/data/`](docs/data/ecobici-trip-history.md) | What the trip files really contain, with the evidence |
| [`.github/workflows/`](.github/workflows/) | CI: lint, types, tests, dependency audit, secret scan, CodeQL, image build and scan |

## What it costs to run

Nothing yet: nothing runs in the cloud, and GitHub Pages serves the preview site at no cost.
[docs/costs.md](docs/costs.md) estimates the planned system from the current pricing pages:

- about USD 60 to 115 a month for the always-on core, depending on database and API sizing;
- plus GKE and Dataflow by the hour, switched off when they are not being shown.

## Limitations

- **There are no forecasts yet.** The map shows the live state as the operator publishes it,
  plus history. The probabilities this project is about arrive in M2.
- **The live record has gaps.** Until the collector moves to the cloud (M1), it runs on a
  development machine and misses the minutes when that machine sleeps.
- **Rebalancing is invisible in the trips.** The operator's trucks move bikes, and this will be
  a measured source of error, not a hidden one.
- **The old network is not mapped.** Trips before October 2022 are not joined to today's
  stations.
- **The data's terms are unstated.** The trip files and the live feed state no licence; see
  [the data notes](docs/data/ecobici-trip-history.md#licence-and-terms-read-on-2026-12-09).
- **This is a one-person project.** It has no on-call rotation and no service-level agreement.

## Data and credit

- **Trip history:** [ECOBICI, Gobierno de la Ciudad de México, datos
  abiertos](https://ecobici.cdmx.gob.mx/datos-abiertos/).
- **Live station data:** Ecobici's [GBFS feed](https://gbfs.mex.lyftbikes.com/gbfs/gbfs.json).
- **Related datasets** are published by SEMOVI and ADIP on
  [datos.cdmx.gob.mx](https://datos.cdmx.gob.mx) under CC BY 4.0.

- **Map:** [MapLibre GL JS](https://maplibre.org) with [OpenFreeMap](https://openfreemap.org)
  tiles (© OpenMapTiles, data © OpenStreetMap contributors).

The collector polls at most once a minute, backs off on errors, and identifies itself with a
User-Agent that links to this repository. The site reads the feed from the visitor's browser,
at most once a minute and only while the tab is visible. The project publishes code and
derived data only, not copies of the source files.

## En español

**¿Habrá bici?** calcula, para cada cicloestación de Ecobici, la probabilidad de que dentro de
15, 30 y 60 minutos haya al menos una bici y al menos un anclaje libre. Lo publicará en un mapa
junto a una boleta que califica cada pronóstico contra lo que pasó.

Hoy ya hay una vista previa pública en
[ericmargay.github.io/ML_EcoBici](https://ericmargay.github.io/ML_EcoBici/). Muestra el estado
en vivo de cada estación y su día típico según el histórico de viajes. Todavía no tiene
pronósticos: llegan en M2.

Detrás del mapa, el proyecto:
- convierte el histórico de viajes publicado por Ecobici en una tabla de demanda, con un solo
  comando (`make demand`);
- graba el estado de las estaciones cada minuto.

Los datos son de ECOBICI, del Gobierno de la Ciudad de México.

## Licence

The code is under the [MIT licence](LICENSE). The data belongs to its publishers; see *Data and
credit*.
