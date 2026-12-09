# Ecobici trip history: what the files contain

What the loader (`src/habra/trips/ecobici_csv.py`) has to handle, and the evidence behind each
rule. Checked on 2026-12-09:

- the first 8 KB of all 202 files (header, encoding and first rows);
- 13 complete files (2022-05 to 2023-01 and 2026-08 to 2026-11).

Row values in this repository's tests are synthetic.

## The catalog

<https://ecobici.cdmx.gob.mx/datos-abiertos/> links one CSV per month, from 2010-02 to
2026-11, with no gaps: 202 files, 9.32 GB.

- **Recent files** weigh 90 to 107 MB and hold 1.4 to 1.6 million trips each.
- **File names** follow no single pattern: `2010-05-may.csv`, `ecobici_2022_10.csv`,
  `202209.csv`, `public_data_web_2026-08_2.csv` and a dozen more. The text of each link is
  always `YYYY-MM`, so the month comes from the link text.
- **Files get replaced.** The files for 2026-06 to 2026-09 were all re-uploaded on
  22 October 2026, and the 2026-08 file name ends in `_2`. The downloader compares the size and
  `Last-Modified` with its `_source.json` record before trusting a local copy.

## Column layouts

The order of the nine columns never changed. Their names did:

| Files | Months | Header (and quirks) |
|------:|--------|---------------------|
| 128 | 2010-02..2019-02, 2019-04..2020-03, 2021-01, 2022-02..2022-07 | `Genero_Usuario,Edad_Usuario,Bici,Ciclo_Estacion_Retiro,Fecha_Retiro,Hora_Retiro,Ciclo_Estacion_Arribo,Fecha_Arribo,Hora_Arribo` |
| 1 | 2019-03 | same, with a trailing comma on every line (an empty 10th column) |
| 9 | 2020-04..2020-07, 2020-09..2020-12, 2021-02 | same as the first, with a UTF-8 byte order mark |
| 1 | 2020-08 | same, plus a 10th column `BikeID` |
| 3 | 2021-03..2021-05 | `...,Ciclo_EstacionArribo,Fecha Arribo,Hora Arribo` (spaces), BOM |
| 1 | 2021-06 | `...,Ciclo_EstacionArribo,Fecha Arribo,Hora_Retiro`: the arrival time is labelled **Hora_Retiro**, a second time; BOM |
| 5 | 2021-07..2021-10, 2021-12 | `...,Ciclo_EstacionArribo,Fecha Arribo,Hora_Arribo`, BOM |
| 3 | 2021-11, 2022-01, 2022-08 | same, without BOM |
| 1 | 2022-09 | `Genero_usuario,Edad_usuario,Bici,CE_retiro,Fecha_retiro,Hora_retiro,CE_arribo,Fecha_arribo,Hora_arribo` |
| 21 | 2022-10..2024-03, 2024-05..2024-07 | `...,Ciclo_EstacionArribo,"Fecha Arribo",Hora_Arribo` (one quoted name) |
| 27 | 2024-04, 2024-10..2026-11 | `...,Ciclo_EstacionArribo,Fecha_Arribo,Hora_Arribo` |
| 2 | 2024-08..2024-09 | every header and every value quoted |

The loader maps columns by position, and checks each name against these spellings after
lower-casing and turning spaces into underscores. An unknown spelling is an error.

## Dates and times

| Months | Format | Example |
|--------|--------|---------|
| 2010-02..2016-07 | ISO date, time with microseconds (not always present) | `2010-02-16`, `12:42:32.160000` |
| 2016-08 onwards | `dd/mm/yyyy`, 24-hour clock, hour sometimes without a leading zero | `01/02/2021`, `8:04:49` |
| 2016-12 | `dd/mm/yyyy`, **12-hour clock** | `01/12/2016`, `12:00:07 AM` |
| 2022-09, old-fleet rows | `dd/mm/yy`, **two-digit year** | `30/08/22`, `07:31:24` |

- **Time zone.** Times are local to Mexico City. Until 30 October 2022 Mexico observed daylight
  saving time; since then it is UTC−6 all year. On 30 October 2022 the hour from 01:00 to 01:59
  happened twice. The 2022-10 file has exactly 7 trips in it, and they are quarantined as
  `ambiguous_local_time`.
- **Line endings.** Some files use CRLF. 2020-12 uses `\r\r\n`.
- **Encoding.** Every file is UTF-8.

## Files are cut by arrival month

In each of the 13 complete files, 100.00 % of arrivals fall in the file's month. The first row
is typically a trip that left on the last evening of the previous month. So:

- departures at the end of the newest month are incomplete until the next file appears;
- `demand/1` keeps only the window where both counts are complete. With the longest trip capped
  at 24 hours, that is from the first month's start to the last month's end minus 24 hours.

## The 2022 renewal: two networks in the files

The system was renewed in 2022, with a new operator, fleet and station network. The live feed
gives the new system's `start_date` as 2022-06-19. In the trip files, the new fleet is visible
by its bike ids, which have 7 digits where the old fleet's had 3 to 5:

| Month | Trips (rows) | New-fleet share | First new-fleet departure |
|-------|-------------:|----------------:|---------------------------|
| 2022-05 to 2022-07 | 405 k – 594 k | 0 % | — |
| 2022-08 | 358,892 | 10.4 % | 2022-08-12 17:07:47 |
| 2022-09 | 332,614 | 38.9 % | |
| 2022-10 onwards | | 100 % | |

The loader decides the network per trip, by bike id. The first model trains from 2022-10.

## Station codes and the live feed

Current-network codes are three digits, zero-padded, or a pair for double stations: `017`,
`387`, `266-267`. They are exactly the live feed's `short_name`. In the feed, 99 stations have
codes `001`–`099` and 12 are pairs.

| Month (new fleet only) | Distinct codes | In today's feed | Departures from those codes |
|------------------------|---------------:|----------------:|----------------------------:|
| 2022-08 | 91 | 90 | 99.97 % |
| 2022-09 | 112 | 111 | 100.00 % |
| 2022-10 | 167 | 166 | 100.00 % |
| 2023-01 | 334 | 332 | 100.00 % |
| 2026-11 | 677 | 677 | 100.00 % |

Values that are not current stations:

- `1000`, a few trips a month, probably a depot or workshop (unconfirmed);
- `NULL` (9 rows in 2022-09);
- the text `Tag ID defectuosa` (2023-01).

The old network's codes (1 to about 480, never padded) are different stations from today's,
even where the numbers coincide. Joining them would need the old stations' locations, which
are published separately on datos.cdmx.gob.mx.

## What gets quarantined

The loader was run with the default rules on the 13 complete files:

| Month | Rows | Quarantined | Main reason |
|-------|-----:|------------:|-------------|
| 2022-05 | 594,329 | 200 (0.03 %) | trips over 24 h |
| 2022-06 | 527,686 | 163 (0.03 %) | trips over 24 h |
| 2022-07 | 405,086 | 227 (0.06 %) | trips over 24 h |
| 2022-08 | 358,892 | 10,039 (2.80 %) | trips over 24 h, some lasting weeks (fleet changeover) |
| 2022-09 | 332,614 | 300 (0.09 %) | trips over 24 h; 9 `NULL` rows |
| 2022-10 | 232,277 | 39 (0.02 %) | 32 over 24 h; 7 ambiguous local times |
| 2022-11 | 422,208 | 28 (0.01 %) | trips over 24 h |
| 2022-12 | 431,484 | 24 (0.01 %) | trips over 24 h |
| 2023-01 | 586,433 | 35 (0.01 %) | 33 over 24 h; 2 invalid codes |
| 2026-08 | 1,473,683 | 45 (0.00 %) | trips over 24 h |
| 2026-09 | 1,498,934 | 31 (0.00 %) | trips over 24 h |
| 2026-10 | 1,599,384 | 30 (0.00 %) | trips over 24 h |
| 2026-11 | 1,412,694 | 39 (0.00 %) | trips over 24 h |

The whole-file limits in `systems/ecobici_cdmx/system.yaml` (at most 5 % quarantined, at
least 98 % of arrivals in the file's month) are set from this table.

None of the 13 complete files has a row with a different number of fields from its header.
Of 1.4 million rows in 2026-11, none is an exact duplicate (same bike, stations and times).

## Personal data

- **What we never read.** The first two columns are the rider's gender and age. The loader skips
  them when reading, and a test checks it.
- **What we never store.** Nothing in this project stores a row per trip. The local download
  cache (`data/raw/trips/`, git-ignored) is a copy of the public files, kept only to avoid
  downloading them again.

## Licence and terms (read on 2026-12-09)

These are notes, not legal advice.

- **The open-data page states no licence.** The site's *Términos y condiciones* cover the bike
  service: memberships, fees and conduct. Its *Aviso de privacidad* covers the operator's
  handling of members' personal data. Neither says how the published trip files may be reused.
- **The city's open-data portal uses CC BY 4.0.** datos.cdmx.gob.mx publishes related Ecobici
  datasets under CC BY 4.0 (Spanish version): daily trips by SEMOVI, station characteristics of
  the new system, and per-bike trips by ADIP. That signals the city's intent (reuse with
  attribution), but it does not formally cover the monthly files.
- **The live feed states no licence.** Its `system_information.license_url` is empty. The GBFS
  specification reads an empty licence as CC0 only from version 3.0, and this feed is 1.0.
- **What the project does:**
  - it credits both sources in the README and on the map;
  - it publishes only derived data (aggregates, forecasts, scores) and code, never the raw files
    or bulk raw snapshots;
  - it keeps its test fixtures small: five stations of live data, and synthetic trip rows.

  Asking SEMOVI for explicit terms before the first public release would settle the question.
