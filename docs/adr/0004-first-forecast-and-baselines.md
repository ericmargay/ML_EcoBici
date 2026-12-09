# ADR 0004: Forecast demand from history, combine it with the live state; baselines first

- **Status:** accepted
- **Date:** 2026-12-09
- **Milestone:** M0 (recorded); implemented in M2 and M3

## Context

The product answers one question per station: the probability that there will be at least one
bike, and at least one free dock, 15, 30 and 60 minutes from now.

- Sixteen years of trip history exist today.
- No public history of station availability exists, so the collector starts recording it now
  (ADR 0005).
- The truth arrives within the hour, so every forecast can be scored.

## Decision

- **First forecast.** From trip history, forecast departures and arrivals per station and
  horizon. Combine them with the bikes and docks the live feed reports now to get the two
  probabilities. Which count distribution to use, and how capacity bounds it, is decided in M2
  with a backtest. This ADR fixes the structure, not the distribution.
- **Baselines ship first and stay on the report card for good:**
  - *persistence*, which says the station stays as it is now;
  - *station × time-of-week*, the historical average for that station at that time of week.
- **Promotion.** A gradient-boosted model, through the scikit-learn API, is the first learned
  model. It is promoted only if, on a time-ordered backtest and for each horizon, it beats both
  the champion and the two baselines by a margin set in config, and it passes the scenario
  suite.
- **Later challengers** follow the same gate: a model trained directly on recorded availability
  once enough snapshots exist, and a PyTorch sequence model.

## Alternatives considered

- **Model availability directly** from snapshots. Not possible on day one, because there is no
  history yet. It becomes a challenger later.
- **A deep sequence model first.** Without a baseline, nobody could tell whether it helps.

## Consequences

- **Rebalancing is a known source of error.** The operator's trucks move bikes, and trips do not
  record it. It will be measured by comparing the changes the model predicts with the changes
  the feed reports, and the report card will say how large it is.
- **The demand table built in M0 is the input** to every model in this ADR.
