# ADR 0003: Read trip files by position, never load rider columns, keep only aggregates

- **Status:** accepted
- **Date:** 2026-12-09
- **Milestone:** M0

## Context

Ecobici publishes 202 monthly trip files (February 2010 to November 2026, 9.3 GB in total).
[docs/data/ecobici-trip-history.md](../data/ecobici-trip-history.md) lists what changed across
them:

- column names, date formats, encodings and line endings;
- a duplicated header name in June 2021;
- two-digit years in September 2022.

Facts the design depends on:

- **Columns:** each row is one trip. The first two columns are the rider's gender and age.
- **Month boundaries:** in every full file checked, 100 % of arrivals fall in the file's month.
  So files are cut by local arrival month, and a trip that leaves on 31 October and docks on
  1 November is in the November file.
- **The 2022 renewal:** a new fleet arrived with 7-digit bike ids, first seen on 2022-08-12.
  From October 2022 on it is the only fleet in the files. Its station codes, zero-padded to
  three digits, are exactly the live feed's `short_name`: in November 2026, 677 of 677 codes
  match, covering 100 % of departures.
- **Time:** times are local (America/Mexico_City). Daylight saving time applied until
  30 October 2022.

## Decision

- **Map columns by position**, and check every header name against the spellings seen in the
  published files. An unseen spelling stops ingestion with an error that names the column.
- **Never read the rider's gender or age.** `usecols` skips them, and a test checks it. The bike
  id is read only to tell the two fleets apart, then dropped.
- **Do not repair untrustworthy rows; quarantine them** with a reason and count them in the
  file's report. The reasons are:
  - missing station or invalid station code;
  - unparseable timestamp;
  - local time that is ambiguous or never happened because of a daylight saving change;
  - negative duration, or a duration above 24 hours.
- **Reject a whole file** if:
  - its structure is broken;
  - more than 5 % of its rows are quarantined;
  - fewer than 98 % of its arrivals fall in its month (a sign of misread dates).
- **Keep only aggregates.** The output is the `demand/1` table: departures and arrivals per
  station and 5-minute interval, in UTC, with one row per interval that has at least one event.
  It is trimmed to the window where both departures and arrivals are complete.
- **Use the current network** (the 7-digit fleet), whose codes are padded to match GBFS. The
  first model trains on October 2022 onwards.
- **Trip-level rows exist only in memory** during ingestion. Downloaded files are a disposable
  local cache: never committed, never uploaded. The cloud job in M1 streams each file and
  discards it.

## Alternatives considered

- **Map columns by name.** This breaks on June 2021, where two columns share a name, and on
  September 2022, where every column was renamed.
- **Read everything, then drop the rider columns.** The personal attributes would then sit in
  memory, where a debug dump or a log line could leak them.
- **Store trips without rider attributes.** They are still one row per person's trip, and the
  forecast does not need them. Origin-destination flows would need them, so they are out of
  scope.
- **A 15-minute base interval.** It is coarser for no saving: 5-minute counts roll up to any
  multiple of 5 minutes.

## Consequences

- Each new file layout needs a person to add the spelling and its test. This is deliberate:
  silent guessing is how bad data reaches a model.
- The old network (2010 to September 2022) is ingestible but cannot be joined to today's
  stations until it is mapped by location, which is a later bonus.
- The last 24 hours of the newest month always fall outside the complete window, until the
  next file arrives.
- Rebalancing by the operator's trucks is not in the trips at all; ADR 0004 deals with that.
