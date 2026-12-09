# ADR 0005: Poll each GBFS feed at most once a minute and keep every snapshot raw

- **Status:** accepted
- **Date:** 2026-12-09
- **Milestone:** M0

## Context

- **What the feed offers.** Ecobici's GBFS feed is GBFS 1.0, with no key needed. It publishes
  `station_status` for 677 stations, with a `ttl` of 10 seconds, plus station information,
  system information and alerts.
- **Why record it.** No public archive of station availability exists, so a snapshot that is not
  recorded is lost.
- **Politeness.** The source is shared with every app in the city, and the rules are: at most
  one poll a minute, back-off on errors, and a User-Agent that says who is calling.

## Decision

- **Polling.** Each feed is polled on a schedule set in the system's config:
  - station status every minute;
  - alerts every 5 minutes;
  - station information every hour;
  - system information every 6 hours.

  Polls start on minute boundaries, so no feed is fetched twice in a minute.
- **Errors.** There are no quick retries. After n failed polls in a row, the next one waits
  60·2^(n−1) seconds, capped at 30 minutes, or the server's `Retry-After` if that is longer.
- **User-Agent.** Every request sends `habra-bici/<version>
  (+https://github.com/ericmargay/ML_EcoBici)`.
- **Feed URLs.** They are pinned in `systems/<id>/system.yaml`. `habra gbfs discover` compares
  them with the live discovery file.
- **Each fetch is written raw first, valid or not:** an envelope with the body, the fetch time
  and the useful headers, gzipped, under
  `raw/gbfs/<system>/<feed>/dt=YYYY-MM-DD/<feed>-<UTC time>.json.gz`.
- **It is then validated** (pydantic models) and published to topic `gbfs.<feed>` as contract
  `gbfs.<feed>/1`. An invalid snapshot stays in the raw store and is not published.
- **Two modes:**
  - a loop, for a laptop or a container;
  - `--once`, which fetches the feeds due this minute and exits, for a scheduler.

## Alternatives considered

- **Poll every 10 seconds**, as the `ttl` allows. That is six times the requests and data, it is
  impolite to a shared source, and it adds little for horizons of 15 to 60 minutes.
- **Keep only the validated data.** A validation bug would then destroy data that cannot be
  fetched again.
- **Keep only the raw data.** Every consumer would then re-implement parsing and validation.

## Consequences

- **Resolution is one minute.** Station status costs about 7.5 KB a minute gzipped, about
  11 MB a day.
- **The local collector misses the minutes when the laptop sleeps.** It is a stop-gap until it
  runs on Cloud Run (M1). Snapshots recorded locally will be uploaded then.
- **Open question for M1:** how to run the once-a-minute poll on Cloud Run. The pricing page read
  on 2026-12-09 says Cloud Run jobs bill at least one minute per execution, which would make a
  job each minute cost as much as an always-on service. A request-billed service called by
  Cloud Scheduler is the likely answer; M1 verifies it before choosing.
