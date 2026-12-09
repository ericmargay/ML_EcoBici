# Test fixtures

Tests replay these files instead of calling the network (pytest-socket blocks sockets).

## `gbfs/`

Responses recorded from Ecobici's public GBFS feed on 2026-12-09, around 21:25 UTC.

- `gbfs.json`, `system_information.json` and `system_alerts.json` are complete.
- `station_information.json` (the Spanish feed) and `station_status.json` keep only five
  stations, chosen for their quirks:

| station_id | short_name | Why it is here |
|-----------:|-----------:|----------------|
| 1 | 710 | an ordinary station |
| 14 | 022 | a zero-padded code, as the trip files write it |
| 291 | 011 | `last_reported` = 86400 ("never"), capacity 0 |
| 313 | 266-267 | a double station with a paired code |
| 374 | 078 | not renting, last report 13 days old |

Re-record with `habra gbfs collect --once --data-root <dir>` and trim with `jq`.

## Trip files

There are no trip files here. Tests write them byte by byte (`tests/conftest.py`), because
BOMs, `\r\r\n` line endings and quoting would be "fixed" by editors and pre-commit hooks if
stored as files. The headers are copied from the published files. The rows are synthetic, and
the rider columns hold sentinel values that the loader must never return.
