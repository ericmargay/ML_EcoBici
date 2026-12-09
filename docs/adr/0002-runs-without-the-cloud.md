# ADR 0002: Run everything offline; put storage and messaging behind small interfaces

- **Status:** accepted
- **Date:** 2026-12-09
- **Milestone:** M0

## Context

The platform will run on Google Cloud, but a contributor must be able to run it on a laptop,
offline, with one command. No test and no CI job may need cloud credentials, because the
repository is public and credentials in CI widen what a malicious pull request could reach.

## Decision

- Code that stores bytes depends on a `BlobStore` protocol (`put`, `get`, `exists`, `list`).
  Code that sends messages depends on a `Publisher` protocol (`publish`). Both live in
  `src/habra/io/`.
- Each protocol has a local implementation now: a folder, and a gzipped JSON-lines file per
  topic and day. The Google Cloud implementations (Cloud Storage, Pub/Sub) come in M1 and must
  pass the same tests, plus tests against the official emulators.
- Keys and messages are shaped for the cloud from the start:
  - keys use Hive-style partitions (`dt=2026-12-09/`), which work as both paths and object names;
  - messages are a JSON document plus string attributes, which is exactly a Pub/Sub message.
- All HTTP goes through one client (`habra.http.make_client`) whose transport tests can replace.
- Tests run with sockets disabled (pytest-socket). Live responses are recorded once into
  `tests/fixtures/` and replayed.

## Alternatives considered

- **Emulators everywhere**: heavier to start, and not every service has one. Emulators will be
  used for the integration tests of the Google Cloud implementations.
- **Mocking SDK calls**: these tests pass while the real call fails, and they break whenever the
  SDK changes.
- **fsspec for storage**: it would work for blobs, but it is a broad abstraction for a
  four-method need, and it does not cover messaging.

## Consequences

- Swapping local for cloud is a wiring change in one place, not a change to the business code.
- The interfaces are kept small on purpose. A capability that only the cloud has (object
  retention, ordering keys) must be added deliberately, with a local equivalent or a documented
  gap.
- Behaviour differs between local and cloud (consistency, message size limits). The emulator
  tests in M1 exist to catch those differences.
